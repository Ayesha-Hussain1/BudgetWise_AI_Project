
"""BudgetWise unusual expense detection using IQR.

Detects statistically unusual transactions, not confirmed fraud.
"""

import numpy as np
import pandas as pd

from config import (
    MIN_IQR_OBSERVATIONS,
    RECURRING_MIN_REPEATS
)


RESULT_COLUMNS = [
    "transaction_id",
    "date",
    "category",
    "amount",
    "method",
    "result",
    "explanation"
]


def _clean(expenses):
    """Clean expense records without modifying the original data."""

    e = expenses.copy()

    required = {"amount", "date", "category"}

    if not required.issubset(e.columns):
        return pd.DataFrame(
            columns=[
                "transaction_id",
                "date",
                "category",
                "amount"
            ]
        )

    if "transaction_id" not in e.columns:
        e["transaction_id"] = [
            f"UNKNOWN-{i}" for i in range(len(e))
        ]

    e["date"] = pd.to_datetime(
        e["date"], errors="coerce"
    )

    e["amount"] = pd.to_numeric(
        e["amount"], errors="coerce"
    )

    e["category"] = (
        e["category"]
        .fillna("Unknown")
        .astype(str)
    )

    e = e[
        np.isfinite(e["amount"])
        & (e["amount"] > 0)
        & e["date"].notna()
    ].copy()

    return e.reset_index(drop=True)


def _recurring_mask(expenses):
    """Identify repeated same-amount payments in the same category."""

    categories = expenses["category"].astype(str)

    amounts = (
        expenses["amount"]
        .round(0)
        .astype(int)
        .astype(str)
    )

    keys = categories + "|" + amounts

    return (
        keys.map(keys.value_counts())
        >= RECURRING_MIN_REPEATS
    )


def iqr_detect(
    expenses,
    min_obs=MIN_IQR_OBSERVATIONS
):
    """Detect unusual high or low expenses using category-specific IQR.

    Returns:
        results: DataFrame of unusual transactions.
        skipped: Categories with insufficient observations.
    """

    e = _clean(expenses)

    rows = []
    skipped = []

    if e.empty:
        return (
            pd.DataFrame(columns=RESULT_COLUMNS),
            skipped
        )

    e["recurring"] = _recurring_mask(e)

    for category, group in e.groupby("category"):

        if len(group) < min_obs:
            skipped.append((category, len(group)))
            continue

        q1, q3 = group["amount"].quantile(
            [0.25, 0.75]
        )

        median = float(group["amount"].median())

        # Prevent near-constant categories from producing
        # excessively narrow anomaly boundaries.
        iqr = max(
            q3 - q1,
            0.05 * median
        )

        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        for _, record in group.iterrows():

            if record["recurring"]:
                continue

            amount = float(record["amount"])

            if amount > upper or amount < lower:

                high = amount > upper

                ratio = (
                    amount / median
                    if median > 0
                    else 0
                )

                rows.append({
                    "transaction_id": record["transaction_id"],

                    "date": record["date"].strftime(
                        "%Y-%m-%d"
                    ),

                    "category": category,

                    "amount": amount,

                    "method": "IQR",

                    "result": (
                        "Unusually high"
                        if high
                        else "Unusually low"
                    ),

                    "explanation": (
                        f"{amount:,.0f} is "
                        f"{'above' if high else 'below'} "
                        f"the normal {category} range "
                        f"({max(lower, 0):,.0f}-"
                        f"{upper:,.0f}). "
                        f"Category median: {median:,.0f}; "
                        f"approximately {ratio:.1f}x typical."
                    )
                })

    return (
        pd.DataFrame(rows, columns=RESULT_COLUMNS),
        skipped
    )
