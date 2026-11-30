
"""Module 4 - Expense Detective (console).

Analyses unusual spending, spending patterns,
frequent small purchases and monthly changes.
"""

import numpy as np
import pandas as pd

from config import (
    MIN_IQR_OBSERVATIONS,
    SIGNIFICANT_CHANGE_PCT,
    SMALL_PURCHASE_MIN_COUNT,
    SMALL_PURCHASE_PERCENTILE
)

from models.anomaly_detector import iqr_detect

from utils import calculations as calc
from utils import console as ui
from utils.validators import check_min_observations


fmt = calc.format_currency

DISCLAIMER = (
    "  Note: these are statistical anomalies - unusual compared "
    "with your own history - not confirmed fraud."
)


# ---------------------------------------------------------
# SHARED HELPERS
# ---------------------------------------------------------

def _expenses(data, user_id):
    """Return valid expense transactions for the selected user."""

    expenses = calc.expenses_only(
        data.get_user_transactions(user_id)
    )

    if expenses.empty:
        return expenses

    expenses = expenses.copy()

    expenses["amount"] = pd.to_numeric(
        expenses["amount"], errors="coerce"
    )

    expenses["date"] = pd.to_datetime(
        expenses["date"], errors="coerce"
    )

    expenses = expenses[
        expenses["amount"].notna()
        & (expenses["amount"] > 0)
        & expenses["date"].notna()
    ].copy()

    expenses["month"] = (
        expenses["date"].dt.strftime("%Y-%m")
    )

    return expenses.reset_index(drop=True)


def pct_change(new, previous):
    """Calculate percentage change."""

    if previous is None or previous == 0:
        return None

    return (new - previous) / previous * 100.0


def trend_label(series, threshold=15.0):
    """Compare the second half of a monthly series with the first."""

    if len(series) < 4:
        return "not enough months"

    half = len(series) // 2

    first = series.iloc[:half].mean()
    second = series.iloc[half:].mean()

    change = pct_change(second, first)

    if change is None:
        return "new spending" if second > 0 else "no spending"

    if change >= threshold:
        return f"increasing ({change:+.0f}%)"

    if change <= -threshold:
        return f"decreasing ({change:+.0f}%)"

    return f"stable ({change:+.0f}%)"


def small_purchase_stats(expenses):
    """Identify purchases at or below the user's amount percentile."""

    threshold = float(
        np.percentile(
            expenses["amount"],
            SMALL_PURCHASE_PERCENTILE
        )
    )

    small = expenses[
        expenses["amount"] <= threshold
    ].copy()

    return threshold, small


# ---------------------------------------------------------
# 1. DISPLAY DETECTIONS
# ---------------------------------------------------------

def show_detections(df, skipped=None):

    if df.empty:
        print("  Nothing unusual was flagged.")
        return

    ui.table(
        [
            "Txn ID",
            "Date",
            "Category",
            "Amount",
            "Method",
            "Result"
        ],
        [
            (
                r.transaction_id,
                r.date,
                r.category,
                fmt(r.amount),
                r.method,
                r.result
            )
            for r in df.itertuples()
        ]
    )

    print("\n  Why flagged:")

    for r in df.itertuples():
        print(
            f"   - {r.transaction_id}: "
            f"{r.explanation}"
        )


# ---------------------------------------------------------
# 2. IQR UNUSUAL TRANSACTION DETECTION
# ---------------------------------------------------------

def run_iqr(data, user_id):

    ui.header("IQR UNUSUAL TRANSACTION DETECTION")

    exp = _expenses(data, user_id)

    if exp.empty:
        print("  No valid expense transactions for this user.")
        return

    results, skipped = iqr_detect(exp)

    if skipped:
        print(
            f"  Skipped categories (fewer than "
            f"{MIN_IQR_OBSERVATIONS} observations): "
            + ", ".join(
                f"{category} ({count})"
                for category, count in skipped
            )
        )

    if len(skipped) == exp["category"].nunique():
        print(
            "  No category has enough history "
            "for a reliable IQR analysis."
        )
        return

    print(
        "\n  Repeated same-amount payments are not "
        "treated as unusual.\n"
    )

    show_detections(results)

    print("\n" + DISCLAIMER)


# ---------------------------------------------------------
# 3. SPENDING PATTERN ANALYSIS
# ---------------------------------------------------------

def spending_patterns(data, user_id):

    ui.header("SPENDING PATTERN ANALYSIS")

    df = data.get_user_transactions(user_id)
    exp = _expenses(data, user_id)

    err = check_min_observations(
        len(exp), 1, "spending analysis"
    )

    if err:
        print("  " + err[0])
        return

    months = calc.months_covered(df)

    if not months or months <= 0:
        print("  Could not calculate the covered months.")
        return

    total = float(exp["amount"].sum())

    print(
        f"  Total spending: {fmt(total)} "
        f"over {months} months"
    )

    print(
        f"  Average per month: {fmt(total / months)}"
        f"   Average per transaction: "
        f"{fmt(exp['amount'].mean())}\n"
    )

    spend = (
        exp.groupby("category")["amount"]
        .sum()
        .sort_values(ascending=False)
    )

    if spend.empty or total <= 0:
        print("  No category spending information available.")
        return

    month_range = [
        str(p) for p in calc.month_range(df)
    ]

    matrix = calc.category_monthly_matrix(
        exp,
        month_range
    )

    rows = []

    for category, value in spend.head(6).items():

        if category in matrix.columns:
            trend = trend_label(matrix[category])
        else:
            trend = "not enough data"

        rows.append((
            category,
            fmt(value),
            f"{value / total * 100:.1f}%",
            trend
        ))

    ui.table(
        ["Top categories", "Total", "Share", "Trend"],
        rows
    )

    overall = calc.monthly_series(df, "expense")

    print(
        "\n  Overall monthly spending trend: "
        f"{trend_label(overall)}"
    )

    recent_categories = [
        category
        for category in spend.head(5).index
        if category in matrix.columns
    ]

    if not recent_categories:
        return

    recent = matrix.tail(6)[recent_categories]

    print("\n  Recent months, top 5 categories:")

    ui.table(
        ["Month"] + list(recent.columns),
        [
            [month] + [
                fmt(value) for value in row
            ]
            for month, row in recent.iterrows()
        ]
    )


# ---------------------------------------------------------
# 4. FREQUENT SMALL PURCHASES
# ---------------------------------------------------------

def small_purchases(data, user_id):

    ui.header("FREQUENT SMALL PURCHASES")

    exp = _expenses(data, user_id)

    err = check_min_observations(
        len(exp), 10, "small purchase analysis"
    )

    if err:
        print("  " + err[0])
        return

    months = calc.months_covered(
        data.get_user_transactions(user_id)
    )

    if not months or months <= 0:
        print("  Could not calculate the covered months.")
        return

    threshold, small = small_purchase_stats(exp)

    total_spending = float(exp["amount"].sum())
    small_total = float(small["amount"].sum())

    print(
        f"  Rule: a purchase is small if it is at or below "
        f"{fmt(threshold)} "
        f"(the {SMALL_PURCHASE_PERCENTILE}th percentile "
        "of your own expenses)."
    )

    print(
        f"  Repeated = at least {SMALL_PURCHASE_MIN_COUNT} "
        "small purchases in a category.\n"
    )

    by_cat = (
        small.groupby("category")["amount"]
        .agg(["count", "sum"])
    )

    by_cat = by_cat[
        by_cat["count"] >= SMALL_PURCHASE_MIN_COUNT
    ].sort_values("sum", ascending=False)

    cat_totals = exp.groupby("category")["amount"].sum()

    if by_cat.empty:

        print(
            "  No category has repeated small purchases "
            "under this rule."
        )

    else:

        ui.table(
            [
                "Category",
                "Count",
                "Combined",
                "Per month",
                "Share of category"
            ],
            [
                (
                    category,
                    int(record["count"]),
                    fmt(record["sum"]),
                    fmt(record["sum"] / months),
                    (
                        f"{record['sum'] / cat_totals[category] * 100:.1f}%"
                        if cat_totals[category] > 0
                        else "N/A"
                    )
                )
                for category, record in by_cat.iterrows()
            ]
        )

    monthly = (
        small.groupby("month")["amount"]
        .agg(["count", "sum"])
        .sort_values("sum", ascending=False)
    )

    print("\n  Months with the highest small-purchase spending:")

    if monthly.empty:
        print("  No small purchases found.")

    else:

        ui.table(
            ["Month", "Count", "Combined"],
            [
                (
                    month,
                    int(record["count"]),
                    fmt(record["sum"])
                )
                for month, record in monthly.head(5).iterrows()
            ]
        )

    share = (
        small_total / total_spending * 100
        if total_spending > 0
        else 0
    )

    print(
        f"\n  Small purchases: {len(small)} transactions, "
        f"{fmt(small_total)} in total "
        f"({share:.1f}% of all spending, about "
        f"{fmt(small_total / months)} per month)."
    )

    print(
        "  These purchases add up, but many may be necessary. "
        "Review them rather than assuming they are waste."
    )


# ---------------------------------------------------------
# 5. MONTHLY SPENDING COMPARISON
# ---------------------------------------------------------

def monthly_comparison(data, user_id):

    ui.header("MONTHLY SPENDING COMPARISON")

    exp = _expenses(data, user_id)

    if exp.empty:
        print("  No expense transactions available.")
        return

    available = sorted(
        exp["month"].dropna().unique()
    )

    if len(available) < 2:
        print(
            "  Need expense records in at least "
            "two different months."
        )
        return

    print(
        f"  Months with expenses: {available[0]} "
        f"to {available[-1]} ({len(available)} months)"
    )

    def ask(label):

        while True:

            month = ui.ask_str(label).strip()

            if month in available:
                return month

            print(
                "  No expense records for that month. "
                "Pick one from the available months."
            )

    prev_month = ask("Earlier month (YYYY-MM)")

    later_months = [
        month for month in available
        if month > prev_month
    ]

    if not later_months:
        print(
            "  No later month is available for comparison."
        )
        return

    while True:

        new_month = ask("Later month (YYYY-MM)")

        if new_month > prev_month:
            break

        print(
            "  The later month must be after "
            "the earlier month."
        )

    previous = (
        exp[exp["month"] == prev_month]
        .groupby("category")["amount"]
        .sum()
    )

    current = (
        exp[exp["month"] == new_month]
        .groupby("category")["amount"]
        .sum()
    )

    rows = []
    increases = []
    decreases = []

    for category in sorted(
        set(previous.index) | set(current.index)
    ):

        old_amount = float(previous.get(category, 0))
        new_amount = float(current.get(category, 0))

        change = new_amount - old_amount

        percentage = pct_change(
            new_amount,
            old_amount
        )

        if percentage is None:

            note = (
                "New spending"
                if new_amount > 0
                else "-"
            )

        else:

            flag = ""

            if abs(percentage) >= SIGNIFICANT_CHANGE_PCT:

                flag = " (significant)"

                if percentage > 0:
                    increases.append(category)
                else:
                    decreases.append(category)

            note = f"{percentage:+.1f}%{flag}"

        rows.append((
            category,
            fmt(old_amount),
            fmt(new_amount),
            fmt(change),
            note
        ))

    total_previous = float(previous.sum())
    total_current = float(current.sum())

    total_change = pct_change(
        total_current,
        total_previous
    )

    ui.table(
        [
            "Category",
            prev_month,
            new_month,
            "Change",
            "% change"
        ],
        rows
    )

    print(
        f"\n  Total: {fmt(total_previous)} -> "
        f"{fmt(total_current)} "
        f"({fmt(total_current - total_previous)}, "
        f"{'n/a' if total_change is None else f'{total_change:+.1f}%'})"
    )

    if increases:
        print(
            "  Significant increases: "
            + ", ".join(increases)
        )

    if decreases:
        print(
            "  Significant decreases: "
            + ", ".join(decreases)
        )


# ---------------------------------------------------------
# MAIN MODULE MENU
# ---------------------------------------------------------

def expense_detective(data, user_id):

    actions = [
        ("IQR unusual transaction detection", run_iqr),
        ("Spending pattern analysis", spending_patterns),
        ("Frequent small purchases", small_purchases),
        ("Monthly spending comparison", monthly_comparison)
    ]

    while True:

        ui.header(
            f"EXPENSE DETECTIVE (user {user_id})"
        )

        for number, (name, _) in enumerate(actions, 1):
            print(f"  {number}. {name}")

        print("  0. Back")

        choice = ui.ask_int(
            "Choose",
            0,
            len(actions)
        )

        if choice == 0:
            return

        actions[choice - 1][1](data, user_id)
