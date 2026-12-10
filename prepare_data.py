"""Clean the Kaggle IKEA furniture CSV for the Flask app.

Usage:
    python prepare_data.py data/raw/IKEA_SA_Furniture_Web_Scrapping_sss.csv

Writes:
    data/furniture_clean.csv  - cleaned rows (one row per item/category listing)
    data/data_card.json       - source, units, row counts and cleaning steps

Units in the source: price and old_price are Saudi riyals (SAR);
width, depth and height are centimetres. No currency conversion is done here.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
OUT_CSV = BASE / "data" / "furniture_clean.csv"
OUT_CARD = BASE / "data" / "data_card.json"

DATASET_URL = "https://www.kaggle.com/datasets/ahmedkallam/ikea-sa-furniture-web-scraping"

# Fill these in from the Kaggle page before submitting.
LICENSE = "CHECK ON KAGGLE PAGE (License field, right side of the dataset page)"
VERSION_OR_DOWNLOAD_DATE = date.today().isoformat()

NUMERIC = ["price", "width", "depth", "height"]


def parse_money(value):
    """'SR 2,375' -> 2375.0 ; 'No old price' / blank -> NaN ; 595 -> 595.0"""
    if pd.isna(value):
        return float("nan")
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"\d[\d,]*(?:\.\d+)?", str(value))   # first number only: 'SR 50/4 pieces' -> 50
    return float(match.group().replace(",", "")) if match else float("nan")


def parse_bool(value):
    text = str(value).strip().lower()
    if text in {"true", "yes", "1"}:
        return True
    if text in {"false", "no", "0"}:
        return False
    return None


def main(raw_path):
    raw = pd.read_csv(raw_path)
    steps = []
    rows_raw = len(raw)

    unnamed = [c for c in raw.columns if c.lower().startswith("unnamed") or c in {"X1", "...1"}]
    df = raw.drop(columns=unnamed)
    if unnamed:
        steps.append(f"Dropped the exported row-index column(s): {unnamed}.")

    required = {"item_id", "name", "category", "price", "width", "depth", "height"}
    missing = required - set(df.columns)
    if missing:
        raise SystemExit(f"CSV is missing expected columns: {sorted(missing)}")

    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    steps.append("Converted price, width, depth and height to numbers (bad values -> missing).")

    if "old_price" in df.columns:
        df["old_price"] = df["old_price"].map(parse_money)
        steps.append("Parsed old_price text such as 'SR 2,375' to a number; 'No old price' -> missing.")
        df["on_sale"] = df["old_price"].notna() & (df["old_price"] > df["price"])
    else:
        df["on_sale"] = False

    for col in ["sellable_online", "other_colors"]:
        if col in df.columns:
            df[col] = df[col].map(parse_bool)
    steps.append("Converted sellable_online and other_colors (Yes/No, TRUE/FALSE) to booleans.")

    before = len(df)
    df = df[df["price"].notna() & (df["price"] > 0)]
    steps.append(f"Removed {before - len(df)} rows with missing or non-positive price.")

    for col in ["width", "depth", "height"]:
        df.loc[df[col] <= 0, col] = float("nan")
    steps.append("Set non-positive dimensions to missing. Missing dimensions are kept as missing, not imputed.")

    before = len(df)
    df = df.drop_duplicates()
    steps.append(
        f"Removed {before - len(df)} exact duplicate rows. The same item_id can appear in more than one "
        "category; those listings are kept, so category charts count listings, not unique products."
    )

    df["category"] = df["category"].astype(str).str.strip()
    df["name"] = df["name"].astype(str).str.strip()

    footprint = df[["width", "depth"]].max(axis=1, skipna=True)
    df["height_to_footprint"] = (df["height"] / footprint).round(4)
    steps.append(
        "Added height_to_footprint = height / max(width, depth). It is unit-free, so it can be compared "
        "with a mesh's shape ratio without assuming the mesh is in centimetres."
    )

    keep = [c for c in [
        "item_id", "name", "category", "price", "old_price", "on_sale", "sellable_online",
        "other_colors", "designer", "short_description", "width", "depth", "height",
        "height_to_footprint", "link",
    ] if c in df.columns]
    df = df[keep].reset_index(drop=True)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_CSV, index=False)

    units = {
        "price": "SAR (Saudi riyal), as listed on IKEA Saudi Arabia",
        "old_price": "SAR; present only when the item showed a previous price",
        "width": "cm", "depth": "cm", "height": "cm",
        "height_to_footprint": "unitless ratio",
    }
    card = {
        "dataset": "IKEA SA Furniture Web Scraping",
        "url": DATASET_URL,
        "license": LICENSE,
        "version_or_download_date": VERSION_OR_DOWNLOAD_DATE,
        "raw_file": Path(raw_path).name,
        "rows_raw": int(rows_raw),
        "rows_clean": int(len(df)),
        "rows_with_all_dimensions": int(df[["width", "depth", "height"]].notna().all(axis=1).sum()),
        "unique_item_ids": int(df["item_id"].nunique()),
        "categories": int(df["category"].nunique()),
        "columns": {c: units.get(c, "text/boolean/id") for c in df.columns},
        "cleaning_steps": steps,
        "topic_connection": (
            "The meshes are ModelNet40 chairs; this table lists real furniture with prices and cm "
            "dimensions. There is no shared identifier, so no mesh is matched to any product row."
        ),
    }
    OUT_CARD.write_text(json.dumps(card, indent=2))
    print(json.dumps({k: card[k] for k in ["rows_raw", "rows_clean", "rows_with_all_dimensions", "categories"]}, indent=2))
    print("Wrote", OUT_CSV, "and", OUT_CARD)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python prepare_data.py <path to raw Kaggle CSV>")
    main(sys.argv[1])
