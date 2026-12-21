import csv
import json
import random
from pathlib import Path

random.seed(11)
FIELDS = ["title", "district", "price", "area", "location"]
CITIES = ["Київ", "Львів", "Одеса", "Харків", "Дніпро"]
out = Path("data/extra.csv")
large = Path("data/large.jsonl")

rows: list[dict[str, str]] = []
if large.exists():
    with large.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row["title"] and len(rows) < 500:
                rows.append({**{k: row[k] for k in FIELDS[:4]}, "location": row["city"]})

for i in range(4500):
    rows.append(
        {
            "title": f"Оренда {i}",
            "district": f"Район {i % 40}",
            "price": str(random.randint(8_000, 120_000)) if i % 9 else "договірна",
            "area": str(random.randint(20, 150)),
            "location": random.choice(CITIES),
        }
    )
for i in range(0, len(rows), 500):
    rows[i] = dict(rows[i], title="")

with out.open("w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=FIELDS, delimiter=";")
    writer.writeheader()
    writer.writerows(rows)
print(f"{out}: {len(rows)} рядків")
