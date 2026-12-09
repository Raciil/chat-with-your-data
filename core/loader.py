"""
loader.py
Part 1 of the project: import a dataset (CSV, Excel, parquet) into pandas.
"""

import re
import unicodedata
from pathlib import Path

import pandas as pd

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".parquet"}


def load_file(file) -> pd.DataFrame:
    """Load a file (path or Streamlit upload) and return a clean DataFrame."""
    name = getattr(file, "name", str(file))
    ext = Path(name).suffix.lower()

    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext}'. Use CSV, Excel (.xlsx/.xls) or parquet."
        )

    if ext == ".csv":
        df = _read_csv(file)
        df = _convert_types(df)
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(file, dtype=str)  # first sheet only
        df = _convert_types(df)
    else:  # parquet already keeps the right types
        df = pd.read_parquet(file)

    df.columns = _clean_column_names(df.columns)
    return df


def _read_csv(file) -> pd.DataFrame:
    """Read a CSV, trying several encodings and auto-detecting the separator."""
    last_error = None
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            if hasattr(file, "seek"):
                file.seek(0)
            return pd.read_csv(file, sep=None, engine="python",
                               dtype=str, encoding=encoding)
        except UnicodeDecodeError as error:
            last_error = error
    raise ValueError(f"Could not read the CSV file: {last_error}")


def _convert_types(df: pd.DataFrame) -> pd.DataFrame:
    """Turn text columns into numbers when it is safe to do so.

    Columns with leading zeros (01001, 0123...) stay as text.
    """
    for col in df.columns:
        series = df[col]
        values = series.dropna().str.strip()
        if values.empty:
            continue
        if values.str.match(r"^0\d").any():  # codes like 01001
            continue
        cleaned = series.str.strip().str.replace(",", ".", regex=False)
        numeric = pd.to_numeric(cleaned, errors="coerce")
        if numeric.notna().sum() == series.notna().sum():
            df[col] = numeric
    return df


def _clean_column_names(columns) -> list:
    """Convert names to snake_case: no accents, no spaces, no symbols."""
    cleaned, seen = [], {}
    for col in columns:
        name = unicodedata.normalize("NFKD", str(col)).encode("ascii", "ignore").decode()
        name = re.sub(r"[^0-9a-zA-Z]+", "_", name).strip("_").lower()
        if not name:
            name = "col"
        if name[0].isdigit():
            name = "c_" + name
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 0
        cleaned.append(name)
    return cleaned


def get_column_info(df: pd.DataFrame) -> pd.DataFrame:
    """Summary table: column name, type, % missing, one example value."""
    examples = []
    for col in df.columns:
        non_null = df[col].dropna()
        examples.append(str(non_null.iloc[0]) if not non_null.empty else "")
    return pd.DataFrame({
        "column": df.columns,
        "type": [str(t) for t in df.dtypes],
        "missing_%": (df.isna().mean() * 100).round(1).values,
        "example": examples,
    })


def data_quality(df: pd.DataFrame) -> dict:
    """duplicates, missing values, outliers (IQR)."""
    outliers = {}
    numeric = df.select_dtypes(include="number")
    for col in numeric.columns:
        q1, q3 = numeric[col].quantile(0.25), numeric[col].quantile(0.75)
        iqr = q3 - q1
        if iqr == 0:
            continue
        count = int(((numeric[col] < q1 - 1.5 * iqr) | (numeric[col] > q3 + 1.5 * iqr)).sum())
        if count:
            outliers[col] = count

    return {
        "duplicate_rows": int(df.duplicated().sum()),
        "missing_cells": int(df.isna().sum().sum()),
        "outliers": outliers,
    }


def clean_data(df: pd.DataFrame):
    """Clean a dataset: remove duplicates, fill missing values.

    Returns the cleaned table and the list of operations performed.
    """
    actions = []

    cleaned = df.drop_duplicates().copy()
    actions.append(f"Lignes en double supprimées : {len(df) - len(cleaned)}")

    for col in cleaned.columns:
        missing = int(cleaned[col].isna().sum())
        if missing == 0:
            continue
        is_number = (pd.api.types.is_numeric_dtype(cleaned[col])
                     and not pd.api.types.is_bool_dtype(cleaned[col]))
        if is_number:
            value = cleaned[col].median()
            cleaned[col] = cleaned[col].fillna(value)
            actions.append(f"{col} : {missing} valeurs manquantes remplacées par la médiane ({value:g})")
        else:
            cleaned[col] = cleaned[col].fillna("Inconnu")
            actions.append(f"{col} : {missing} valeurs manquantes remplacées par « Inconnu »")

    return cleaned, actions