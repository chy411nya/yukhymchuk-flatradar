import time
import tracemalloc
from pathlib import Path

from flatradar.domain.parsing import to_listing
from flatradar.services.pipeline import PipelineStats, build_pipeline, collect
from flatradar.sources.json_file import read_rows_jsonl

path = Path("data/large.jsonl")


def lazy() -> int:
    stats = PipelineStats()
    collect(build_pipeline(path, stats), stats)
    return stats.kept


def greedy() -> int:
    rows = list(read_rows_jsonl(path))
    parsed = [to_listing(r) for r in rows]
    valid = [x for x in parsed if x is not None]
    seen, unique = set(), []
    for x in valid:
        if x.key not in seen:
            seen.add(x.key)
            unique.append(x)
    return len(unique)


for name, fn in (("генераторний конвеєр", lazy), ("проміжні списки", greedy)):
    tracemalloc.start()
    t0 = time.perf_counter()
    n = fn()
    elapsed = time.perf_counter() - t0
    peak = tracemalloc.get_traced_memory()[1] / 1024 / 1024
    tracemalloc.stop()
    print(f"{name:22} {n} записів  {elapsed:.2f} с  пік {peak:.1f} МБ")
