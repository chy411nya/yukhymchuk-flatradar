import argparse
import logging
import time
import tracemalloc
from collections.abc import Callable
from contextlib import ExitStack
from itertools import islice
from pathlib import Path

from pydantic import ValidationError

from flatradar.config import Settings, mask
from flatradar.errors import ConfigError, FlatRadarError, SourceError
from flatradar.logging_setup import setup
from flatradar.services.pipeline import Pipeline, PipelineStats, batched, collect
from flatradar.services.ports import Source
from flatradar.sources.api import ApiSource
from flatradar.sources.async_api import AsyncApiSource
from flatradar.sources.async_client import make_async_client
from flatradar.sources.csv_file import CsvSource
from flatradar.sources.http_client import make_client
from flatradar.sources.json_file import JsonSource
from flatradar.sources.jsonl import JsonlSource
from flatradar.storage.db import make_engine, make_session_factory, session_scope
from flatradar.storage.models import Base
from flatradar.storage.repository import SqlListingRepository

FACTORIES: dict[str, Callable[[Path], Source]] = {
    ".json": JsonSource,
    ".jsonl": JsonlSource,
    ".csv": CsvSource,
}

logger = logging.getLogger(__name__)


def build_source(path: Path) -> Source:
    try:
        factory = FACTORIES[path.suffix]
    except KeyError:
        raise SourceError(
            f"unsupported file type: {path.suffix} (supported: {', '.join(FACTORIES)})"
        ) from None
    return factory(path)


def print_stats(stats: PipelineStats) -> None:
    print(f"Прочитано записів:  {stats.read}")
    print(f"Відхилено:          {stats.invalid}")
    print(f"Дублікатів:         {stats.duplicates}")
    print(f"Залишилось:         {stats.kept}")
    if stats.stored is not None:
        print(f"Записано в базу:    {stats.stored}")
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


def build_parser(settings: Settings) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="flatradar")
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="файли з даними (.json, .jsonl, .csv); типово DATA_PATH із .env",
    )
    parser.add_argument("--stats", action="store_true", help="додати час і пік пам'яті")
    parser.add_argument("--preview", type=int, metavar="N", help="показати перші N записів")
    parser.add_argument(
        "--batch-size",
        type=int,
        nargs="?",
        const=settings.batch_size,
        metavar="N",
        help="порахувати пакети по N (типово BATCH_SIZE)",
    )
    parser.add_argument("--db", type=Path, metavar="PATH", help="записати результат у базу SQLite")
    parser.add_argument(
        "--api-url", metavar="URL", help="читати оголошення з HTTP-API (типово API_BASE_URL)"
    )
    parser.add_argument("--async-api", action="store_true", help="читати API паралельно (asyncio)")
    parser.add_argument(
        "--concurrency",
        type=int,
        default=settings.concurrency,
        metavar="N",
        help="скільки запитів одночасно з --async-api (типово CONCURRENCY)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="перекриває значення з .env і змінних середовища",
    )
    return parser


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as exc:
        raise ConfigError(
            f"invalid settings: {exc.error_count()} error(s), see .env.example"
        ) from exc


def run_with_storage(pipeline: Pipeline, db_path: Path, batch_size: int) -> PipelineStats:
    """Створює схему, якщо її немає, і пише потік оголошень у базу."""
    engine = make_engine(db_path)
    try:
        Base.metadata.create_all(engine)
        factory = make_session_factory(engine)
        with session_scope(factory) as session:
            stats = pipeline.run_into(SqlListingRepository(session, batch_size))
    finally:
        engine.dispose()
    return stats


def build_api_source(
    args: argparse.Namespace, base_url: str, token: str, stack: ExitStack
) -> Source:
    """Один ключ --async-api вирішує, яке джерело збере композиційний корінь."""
    if args.async_api:
        client = make_async_client(base_url, token, concurrency=args.concurrency)
        return AsyncApiSource(client, concurrency=args.concurrency)
    return ApiSource(stack.enter_context(make_client(base_url, token)))


def build_sources(args: argparse.Namespace, settings: Settings, stack: ExitStack) -> list[Source]:
    base_url = args.api_url or settings.api_base_url
    paths = args.paths or ([] if base_url else [settings.data_path])
    sources: list[Source] = [build_source(path) for path in paths]
    if base_url:
        token = settings.api_token.get_secret_value()
        logger.info("API source: %s (token %s)", base_url, mask(token))
        sources.append(build_api_source(args, base_url, token, stack))
    return sources


def run(args: argparse.Namespace, settings: Settings) -> None:
    with ExitStack() as stack:
        execute(args, settings, Pipeline(build_sources(args, settings, stack)))


def execute(args: argparse.Namespace, settings: Settings, pipeline: Pipeline) -> None:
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

    if args.db:
        stats = run_with_storage(pipeline, args.db, settings.batch_size)
        print_stats(stats)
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


def main(argv: list[str] | None = None) -> None:
    setup("INFO")
    try:
        settings = load_settings()
        args = build_parser(settings).parse_args(argv)
        setup(args.log_level or settings.log_level)
        token = settings.api_token.get_secret_value()
        if token:
            logger.debug("api token configured: %s", mask(token))
        run(args, settings)
    except FlatRadarError as exc:
        logger.error("%s", exc)
        raise SystemExit(1) from exc
    except Exception as exc:
        logger.exception("unexpected error")
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
