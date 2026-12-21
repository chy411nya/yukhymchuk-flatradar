import argparse
from pathlib import Path

from flatradar.services.pipeline import count_by_city, load_listings


def main() -> None:
    parser = argparse.ArgumentParser(prog="flatradar")
    parser.add_argument("path", type=Path, help="файл із даними")
    args = parser.parse_args()

    listings = load_listings(args.path)
    print(f"Завантажено оголошень: {len(listings)}")
    for city, count in count_by_city(listings).most_common():
        print(f"  {city}: {count}")


if __name__ == "__main__":
    main()
