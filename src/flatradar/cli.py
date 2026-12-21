import argparse
import time
import tracemalloc
from itertools import islice
from pathlib import Path

from flatradar.config import Settings
from flatradar.services.pipeline import PipelineStats, batched, build_pipeline, collect


def print_stats(stats: PipelineStats) -> None:
    print(f"Прочитано записів:  {stats.read}")
    print(f"Відхилено:          {stats.invalid}")
    print(f"Дублікатів:         {stats.duplicates}")
    print(f"Залишилось:         {stats.kept}")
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


def main() -> None:
    parser = argparse.ArgumentParser(prog="flatradar")
    settings = Settings()
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=Path(settings.data_path),
        help="файл із даними (.json або .jsonl); типово DATA_PATH із .env",
    )
    parser.add_argument("--stats", action="store_true", help="додати час і пік пам'яті")
    parser.add_argument("--preview", type=int, metavar="N", help="показати перші N записів")
    parser.add_argument("--batch-size", type=int, metavar="N", help="порахувати пакети по N")
    args = parser.parse_args()

    stats = PipelineStats()
    pipeline = build_pipeline(args.path, stats)

    if args.preview:
        for listing in islice(pipeline, args.preview):
            print(listing)
        print(f"прочитано рядків: {stats.read}")
        return

    if args.batch_size:
        count = sum(1 for _ in batched(pipeline, args.batch_size))
        print(f"Пакетів по {args.batch_size}: {count}")
        return

    if args.stats:
        tracemalloc.start()
    t0 = time.perf_counter()
    collect(pipeline, stats)
    elapsed = time.perf_counter() - t0
    print_stats(stats)
    if args.stats:
        peak = tracemalloc.get_traced_memory()[1] / 1024 / 1024
        tracemalloc.stop()
        print(f"Час: {elapsed:.2f} с, пік пам'яті: {peak:.1f} МБ")


if __name__ == "__main__":
    main()
