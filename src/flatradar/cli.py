import argparse
import time
import tracemalloc
from collections.abc import Callable
from itertools import islice
from pathlib import Path

from flatradar.config import Settings
from flatradar.services.pipeline import Pipeline, PipelineStats, batched, collect
from flatradar.services.ports import Source
from flatradar.sources.csv_file import CsvSource
from flatradar.sources.json_file import JsonSource
from flatradar.sources.jsonl import JsonlSource

FACTORIES: dict[str, Callable[[Path], Source]] = {
    ".json": JsonSource,
    ".jsonl": JsonlSource,
    ".csv": CsvSource,
}


def build_source(path: Path) -> Source:
    try:
        factory = FACTORIES[path.suffix]
    except KeyError:
        raise SystemExit(
            f"unsupported file type: {path.suffix} (supported: {', '.join(FACTORIES)})"
        ) from None
    return factory(path)


def print_stats(stats: PipelineStats) -> None:
    print(f"Прочитано записів:  {stats.read}")
    print(f"Відхилено:          {stats.invalid}")
    print(f"Дублікатів:         {stats.duplicates}")
    print(f"Залишилось:         {stats.kept}")
    for name, count in stats.by_source.items():
        print(f"  з {name}: {count}")
    if stats.price_count:
        print(f"Ціна: min={stats.price_min} max={stats.price_max} avg={stats.price_avg:.0f}")
    for city, count in stats.by_city.most_common():
        print(f"  {city}: {count}")
    ranked = sorted(
        ((agg.avg, key) for key, agg in stats.by_district.items() if agg.avg is not None),
        reverse=True,
    )
    if ranked:
        print("Найдорожчі райони (середня ціна за м²):")
        for avg, (city, district) in ranked[:5]:
            print(f"  {city}, {district}: {avg:.0f}")


def main(argv: list[str] | None = None) -> None:
    settings = Settings()
    parser = argparse.ArgumentParser(prog="flatradar")
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="файли з даними (.json, .jsonl, .csv); типово DATA_PATH із .env",
    )
    parser.add_argument("--stats", action="store_true", help="додати час і пік пам'яті")
    parser.add_argument("--preview", type=int, metavar="N", help="показати перші N записів")
    parser.add_argument("--batch-size", type=int, metavar="N", help="порахувати пакети по N")
    args = parser.parse_args(argv)

    paths = args.paths or [Path(settings.data_path)]
    pipeline = Pipeline([build_source(p) for p in paths])
    stats = PipelineStats()
    stream = pipeline.stream(stats)

    if args.preview:
        for listing in islice(stream, args.preview):
            print(listing)
        print(f"прочитано рядків: {stats.read}")
        return

    if args.batch_size:
        count = sum(1 for _ in batched(stream, args.batch_size))
        print(f"Пакетів по {args.batch_size}: {count}")
        return

    if args.stats:
        tracemalloc.start()
    t0 = time.perf_counter()
    collect(stream, stats)
    elapsed = time.perf_counter() - t0
    print_stats(stats)
    if args.stats:
        peak = tracemalloc.get_traced_memory()[1] / 1024 / 1024
        tracemalloc.stop()
        print(f"Час: {elapsed:.2f} с, пік пам'яті: {peak:.1f} МБ")


if __name__ == "__main__":
    main()
