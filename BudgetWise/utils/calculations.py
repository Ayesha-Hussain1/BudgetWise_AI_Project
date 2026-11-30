"""Shared financial calculations used by every module."""
import math

import numpy as np
import pandas as pd

from config import (ALL_CATEGORIES, CURRENCY, PAYMENT_MODES, TRANSACTION_COLUMNS)


def format_currency(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return f"{CURRENCY}0"
    if not math.isfinite(value):
        return f"{CURRENCY}0"
    sign = "-" if value < 0 else ""
    return f"{sign}{CURRENCY}{abs(value):,.0f}"


def normalize_transactions(df):
    """Return a clean copy: standard columns/types, invalid rows removed."""
    out = df.copy()
    for col in TRANSACTION_COLUMNS:
        if col not in out.columns:
            out[col] = ""
    out = out[TRANSACTION_COLUMNS].copy()
    for col in ["transaction_id", "original_transaction_id", "user_id",
                "location", "payment_mode", "category", "transaction_type"]:
        out[col] = out[col].astype(str).str.strip()
    out["transaction_type"] = out["transaction_type"].str.lower()
    cat_map = {c.lower(): c for c in ALL_CATEGORIES}
    pay_map = {p.lower(): p for p in PAYMENT_MODES}
    out["category"] = out["category"].map(lambda v: cat_map.get(v.lower(), v))
    out["payment_mode"] = out["payment_mode"].map(lambda v: pay_map.get(v.lower(), v))
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
    valid = (
        out["date"].notna()
        & np.isfinite(out["amount"])
        & (out["amount"] > 0)
        & out["transaction_type"].isin(["income", "expense"])
        & (out["user_id"] != "")
        & (out["transaction_id"] != "")
    )
    out = out[valid].copy()
    out["month"] = out["date"].dt.strftime("%Y-%m")
    return out.sort_values(["date", "transaction_id"]).reset_index(drop=True)


def expenses_only(df):
    return df[df["transaction_type"] == "expense"]


def income_only(df):
    return df[df["transaction_type"] == "income"]


def savings_rate(income, expenses):
    """((income - expenses) / income) * 100; 0 when income is zero."""
    if not income or income <= 0:
        return 0.0
    return (income - expenses) / income * 100.0


def totals(df):
    income = float(income_only(df)["amount"].sum()) if len(df) else 0.0
    expenses = float(expenses_only(df)["amount"].sum()) if len(df) else 0.0
    return {
        "income": income,
        "expenses": expenses,
        "balance": income - expenses,
        "savings_rate": savings_rate(income, expenses),
    }


def month_range(df):
    """PeriodIndex covering every month between the first and last transaction."""
    if df is None or len(df) == 0:
        return pd.PeriodIndex([], freq="M")
    return pd.period_range(df["date"].min().to_period("M"),
                           df["date"].max().to_period("M"), freq="M")


def months_covered(df):
    return len(month_range(df))


def monthly_summary(df, fill_missing=False):
    """DataFrame indexed by 'YYYY-MM' with income, expenses and balance."""
    cols = ["income", "expenses", "balance"]
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=cols)
    pivot = (df.pivot_table(index="month", columns="transaction_type",
                            values="amount", aggfunc="sum", fill_value=0.0))
    for c in ("income", "expense"):
        if c not in pivot.columns:
            pivot[c] = 0.0
    out = pd.DataFrame({"income": pivot["income"], "expenses": pivot["expense"]})
    if fill_missing:
        idx = [str(p) for p in month_range(df)]
        out = out.reindex(idx, fill_value=0.0)
    out["balance"] = out["income"] - out["expenses"]
    return out.sort_index()


def monthly_series(df, transaction_type="expense"):
    """Series of monthly totals over the full month range (missing months = 0)."""
    rng = month_range(df)
    if len(rng) == 0:
        return pd.Series(dtype=float)
    sub = df[df["transaction_type"] == transaction_type]
    sums = sub.groupby("month")["amount"].sum()
    return pd.Series([float(sums.get(str(p), 0.0)) for p in rng],
                     index=[str(p) for p in rng], dtype=float)


def category_spending(df):
    exp = expenses_only(df)
    return exp.groupby("category")["amount"].sum().sort_values(ascending=False)


def payment_spending(df):
    exp = expenses_only(df)
    return exp.groupby("payment_mode")["amount"].sum().sort_values(ascending=False)


def category_monthly_matrix(expenses, all_months=None):
    """Months x categories matrix of expense totals (missing = 0)."""
    if expenses is None or len(expenses) == 0:
        return pd.DataFrame()
    pivot = expenses.pivot_table(index="month", columns="category",
                                 values="amount", aggfunc="sum", fill_value=0.0)
    idx = all_months if all_months is not None else \
        [str(p) for p in month_range(expenses)]
    return pivot.reindex(idx, fill_value=0.0)


def average_monthly_by_category(df):
    """Average monthly spend per category over the user's full month range."""
    n = months_covered(df)
    if n == 0:
        return {}
    spend = expenses_only(df).groupby("category")["amount"].sum()
    return {c: float(v) / n for c, v in spend.items()}


def filter_transactions(df, category=None, transaction_type=None, month=None,
                        payment_mode=None, search=None):
    """Apply combinable filters. None / 'All' / '' means no filter."""
    def active(v):
        return v not in (None, "", "All")
    out = df
    if active(category):
        out = out[out["category"] == category]
    if active(transaction_type):
        out = out[out["transaction_type"] == str(transaction_type).lower()]
    if active(month):
        out = out[(out["month"] == month) |
                  (out["date"].dt.strftime("%Y-%m-%d") == month)]
    if active(payment_mode):
        out = out[out["payment_mode"] == payment_mode]
    if active(search):
        q = str(search).strip().lower()
        hay = (out["transaction_id"] + " " + out["category"] + " "
               + out["date"].dt.strftime("%Y-%m-%d") + " "
               + out["amount"].map(lambda a: f"{a:g}") + " "
               + out["payment_mode"] + " " + out["transaction_type"] + " "
               + out["location"]).str.lower()
        out = out[hay.str.contains(q, regex=False)]
    return out
