"""Initialize an empty database or explicitly replace the snapshot."""
import argparse
import logging

from sqlalchemy import select

from .auth import provision, signing_key
from .datasets import load
from .db import SessionLocal
from .models import Dataset


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=["demo","uci"], default="demo")
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    signing_key()
    with SessionLocal.begin() as db:
        provision(db)
        if not args.replace and db.scalar(select(Dataset.id).limit(1)):
            print("Keeping the existing snapshot. Use --replace to switch datasets.")
            return
        ds = load(db, args.source)
        print(f"{ds.source}: {ds.row_count:,} lines, {ds.start_date} to {ds.end_date}")


if __name__ == "__main__":
    main()
