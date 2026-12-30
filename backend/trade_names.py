"""Optional real names from Dubai Pulse (data/raw/trade_name.csv).

Only trade_name_en / trade_name_ar are ever read. Owner, partner and licence columns are not
loaded. Real names are used for ML training only and never appear in the demo dataset.

Run `python -m backend.trade_names` to print the actual columns of the file.
"""
import sys
from pathlib import Path

import pandas as pd

from .config import TRADE_NAMES_CSV

WANTED = ("trade_name_en", "trade_name_ar")


def show_columns(path: Path = TRADE_NAMES_CSV) -> list[str]:
    columns = list(pd.read_csv(path, nrows=0, encoding="utf-8-sig").columns)
    print(f"Columns in {path.name}: {columns}")
    return columns


def load_trade_names(path: Path = TRADE_NAMES_CSV, limit: int = 4000, seed: int = 42) -> list[tuple[str, str]]:
    """Return a sample of (name_en, name_ar); an empty list when the file is absent."""
    if not path.exists():
        return []
    columns = {c.strip().lower(): c for c in show_columns(path)}
    if WANTED[0] not in columns:
        raise ValueError(f"{path.name} has no '{WANTED[0]}' column. Found: {list(columns.values())}")
    use = [columns[w] for w in WANTED if w in columns]
    df = pd.read_csv(path, usecols=use, dtype=str, keep_default_na=False, encoding="utf-8-sig",
                     on_bad_lines="skip")
    df = df.rename(columns={columns[w]: w for w in WANTED if w in columns})
    if WANTED[1] not in df:
        df[WANTED[1]] = ""
    df = df.apply(lambda s: s.str.strip())
    df = df[df.trade_name_en.str.len() >= 5].drop_duplicates("trade_name_en")
    df = df.sample(min(limit, len(df)), random_state=seed)
    return list(df[list(WANTED)].itertuples(index=False, name=None))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if not TRADE_NAMES_CSV.exists():
        print(f"{TRADE_NAMES_CSV} not found: fictional names will be used.")
    else:
        names = load_trade_names()
        print(f"Sampled {len(names)} unique names for ML training.")
        from .demo import generate_demo
        real = {n.casefold() for n, _ in load_trade_names(limit=10**9)}
        clash = [c["name_en"] for c in generate_demo()["customers"] if c["name_en"].casefold() in real]
        print("Demo names that match a real trade name:", clash or "none")
