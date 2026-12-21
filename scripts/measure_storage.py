import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

SOURCE = Path("data/flatradar.db")
QUERIES = {
    "WHERE price = ?  (близько 112 тис. значень)": (
        "SELECT * FROM listings WHERE price = 64040",
        50,
    ),
    "WHERE district = ?  (40 різних значень)": (
        "SELECT * FROM listings WHERE district = 'Район 17'",
        20,
    ),
    "WHERE city = ? LIMIT 20  (5 різних значень)": (
        "SELECT * FROM listings WHERE city = 'Київ' LIMIT 20",
        200,
    ),
    "GROUP BY city  (по всій таблиці)": ("SELECT city, count(*) FROM listings GROUP BY city", 5),
}


def timed(conn: sqlite3.Connection, sql: str, repeats: int) -> float:
    conn.execute(sql).fetchall()
    t0 = time.perf_counter()
    for _ in range(repeats):
        conn.execute(sql).fetchall()
    return (time.perf_counter() - t0) / repeats * 1000


def plan(conn: sqlite3.Connection, sql: str) -> str:
    return "; ".join(row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + sql))


def index_experiment() -> None:
    workdir = Path(tempfile.mkdtemp())
    db = workdir / "copy.db"
    shutil.copy(SOURCE, db)
    conn = sqlite3.connect(db)
    rows = conn.execute("SELECT count(*) FROM listings").fetchone()[0]
    print(f"Рядків у таблиці: {rows}")

    results: dict[str, list[tuple[float, str]]] = {name: [] for name in QUERIES}
    sizes: list[float] = []
    for with_index in (False, True):
        conn.execute("DROP INDEX IF EXISTS ix_listings_district")
        conn.execute("DROP INDEX IF EXISTS ix_listings_city")
        conn.execute("DROP INDEX IF EXISTS ix_listings_price")
        if with_index:
            conn.execute("CREATE INDEX ix_listings_price ON listings (price)")
            conn.execute("CREATE INDEX ix_listings_district ON listings (district)")
            conn.execute("CREATE INDEX ix_listings_city ON listings (city)")
        conn.commit()
        conn.execute("VACUUM")
        sizes.append(db.stat().st_size / 1024 / 1024)
        for name, (sql, repeats) in QUERIES.items():
            results[name].append((timed(conn, sql, repeats), plan(conn, sql)))

    print(f"\n{'Запит':46} {'без індексу':>12} {'з індексом':>11}")
    for name, (without, with_) in results.items():
        print(f"{name:46} {without[0]:9.2f} мс {with_[0]:8.2f} мс")
    for name, (without, with_) in results.items():
        print(f"\n{name}\n  без індексу: {without[1]}\n  з індексом : {with_[1]}")
    growth = (sizes[1] / sizes[0] - 1) * 100
    print(f"\nРозмір файлу бази: {sizes[0]:.1f} МБ -> {sizes[1]:.1f} МБ (+{growth:.0f} %)")
    conn.close()
    shutil.rmtree(workdir, ignore_errors=True)


def commit_experiment(rows: int = 20_000) -> None:
    data = [(f"t{i}", f"Район {i % 40}", "Київ", 1000 + i, 50.0) for i in range(rows)]
    sql = "INSERT INTO listings (title, district, city, price, area_m2, created_at) VALUES (?, ?, ?, ?, ?, datetime('now'))"
    schema = (
        "CREATE TABLE listings (id INTEGER PRIMARY KEY, title VARCHAR(200) NOT NULL, district VARCHAR(200) NOT NULL,"
        " city VARCHAR(100) NOT NULL, price INTEGER, area_m2 FLOAT, created_at DATETIME NOT NULL,"
        " UNIQUE (title, district))"
    )
    print(f"\n{'Як пишемо':34} {'Час':>9} {'Рядків за секунду':>20}")
    for name in ("коміт після кожного рядка", "одна транзакція", "executemany, одна транзакція"):
        workdir = Path(tempfile.mkdtemp())
        conn = sqlite3.connect(workdir / "w.db", isolation_level=None)
        conn.execute(schema)
        t0 = time.perf_counter()
        if name.startswith("коміт"):
            for row in data:
                conn.execute("BEGIN")
                conn.execute(sql, row)
                conn.execute("COMMIT")
        elif name == "одна транзакція":
            conn.execute("BEGIN")
            for row in data:
                conn.execute(sql, row)
            conn.execute("COMMIT")
        else:
            conn.execute("BEGIN")
            conn.executemany(sql, data)
            conn.execute("COMMIT")
        elapsed = time.perf_counter() - t0
        print(f"{name:34} {elapsed:7.2f} с {rows / elapsed:20,.0f}")
        conn.close()
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    index_experiment()
    commit_experiment()
