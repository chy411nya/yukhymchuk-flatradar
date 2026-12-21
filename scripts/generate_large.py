import json
import random
from pathlib import Path

CITIES = ["Київ", "Львів", "Одеса", "Харків"]
DISTRICTS = [f"Район {i}" for i in range(1, 21)]

path = Path("data/large.jsonl")
random.seed(42)
with path.open("w", encoding="utf-8") as f:
    for i in range(200_000):
        row = {
            "title": f"Квартира {i % 500}",
            "district": random.choice(DISTRICTS),
            "price": str(random.randint(8_000, 120_000)),
            "area": str(random.randint(20, 150)),
            "city": random.choice(CITIES),
        }
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
print(f"{path}: {path.stat().st_size / 1024 / 1024:.1f} МБ")
