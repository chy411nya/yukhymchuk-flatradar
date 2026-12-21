import json
import random
from pathlib import Path

random.seed(7)
KINDS = ["1-кімнатна", "2-кімнатна", "3-кімнатна", "Студія", "Будинок"]
CITIES = ["Київ", "Львів", "Одеса", "Харків", "Дніпро"]
path = Path("data/large.jsonl")

prev = None
with path.open("w", encoding="utf-8") as f:
    for i in range(200_000):
        if i % 10 == 3 and prev is not None:
            row = dict(prev)
        else:
            row = {
                "title": f"{random.choice(KINDS)} {i}",
                "district": f"Район {i % 40}",
                "price": str(random.randint(8_000, 120_000)) if i % 7 else "договірна",
                "area": str(random.randint(20, 150)),
                "city": random.choice(CITIES),
            }
        if i % 1000 == 0:
            row = dict(row, title="")
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        prev = row
print(f"{path}: {path.stat().st_size / 1024 / 1024:.1f} МБ")
