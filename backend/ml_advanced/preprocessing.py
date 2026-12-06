import re
import unicodedata

import pandas as pd
import numpy as np


def normalize_district(value):

    if pd.isna(value):
        return "unknown"

    value = unicodedata.normalize(
        "NFC", str(value)
    )

    value = value.casefold().strip()

    value = re.sub(
        r"\s+", " ", value
    )

    return value or "unknown"


def clean_data(df):

    df = df.copy()

    df["district"] = df["district"].apply(
        normalize_district
    )

    df["price"] = pd.to_numeric(
        df["price"], errors="coerce"
    )

    df["area"] = pd.to_numeric(
        df["area"], errors="coerce"
    )

    df.replace(
        [np.inf, -np.inf],
        np.nan,
        inplace=True
    )

    df = df.dropna(
        subset=[
            "price",
            "area",
            "latitude",
            "longitude"
        ]
    )

    df = df[
        (df["price"] > 0)
        & (df["area"] > 0)
    ].copy()

    df["price_per_m2"] = (
        df["price"] / df["area"]
    )

    return df.reset_index(drop=True)
