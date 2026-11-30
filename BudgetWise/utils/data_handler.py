"""Shared data layer: loading, saving and ownership rules for all CSV files.

The original dataset is READ-ONLY. App-created transactions live in
app_transactions.csv; deletions are tracked in deleted_transactions.csv.
Editing a record from the original dataset marks the old row as deleted and
stores the corrected version as an app transaction (original_transaction_id
keeps the link).
"""
import math
import os
import re
from datetime import datetime

import pandas as pd

import config
from utils import calculations as calc
from utils.validators import (ValidationError, ensure_valid, parse_date,
                              validate_budget, validate_contribution,
                              validate_forecast_record, validate_goal,
                              validate_transaction)


def _natural_key(text):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", str(text))]


def _read_csv(path, columns):
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame(columns=columns)
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    for col in columns:
        if col not in df.columns:
            df[col] = ""
    return df


def _write_csv(df, path):
    tmp = path.with_suffix(".tmp")
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)


def _next_id(existing, prefix, width):
    numbers = [int(m.group(1)) for v in existing
               if (m := re.fullmatch(prefix + r"(\d+)", str(v)))]
    return f"{prefix}{(max(numbers) + 1 if numbers else 1):0{width}d}"


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class DataHandler:
    def __init__(self):
        self.warnings = []
        self.refresh()

    # ------------------------------------------------------------------ loading
    def refresh(self):
        self.warnings = []
        if not config.MASTER_DATA.exists() or config.MASTER_DATA.stat().st_size == 0:
            raise FileNotFoundError(
                f"Dataset missing or empty: {config.MASTER_DATA}\n"
                "Place budgetwise_finance_dataset_final.csv in the data/ folder "
                "(or run: python tools/generate_sample_data.py for test data).")
        self._master_raw = _read_csv(config.MASTER_DATA, config.TRANSACTION_COLUMNS)
        self._app_raw = _read_csv(config.TRANSACTIONS_FILE, config.TRANSACTION_COLUMNS)
        self._deleted = _read_csv(config.DELETED_FILE, config.DELETED_COLUMNS)
        self._combined = None
        self._check_dataset()

    def _check_dataset(self):
        m = calc.normalize_transactions(self._master_raw)
        dropped = len(self._master_raw) - len(m)
        if dropped:
            self.warnings.append(f"{dropped} unusable rows in the dataset were ignored.")
        unknown = sorted(set(m["category"]) - set(config.ALL_CATEGORIES))
        if unknown:
            self.warnings.append(
                "Dataset categories not in config.py: " + ", ".join(unknown)
                + " (update config.ALL_CATEGORIES / EXPENSE / INCOME lists).")
        unknown_pay = sorted(set(m["payment_mode"]) - set(config.PAYMENT_MODES))
        if unknown_pay:
            self.warnings.append(
                "Payment methods not in config.py: " + ", ".join(unknown_pay))

    def load_all_transactions(self):
        """Original + app transactions, minus deleted ones (cached)."""
        if self._combined is None:
            frames = [calc.normalize_transactions(self._master_raw),
                      calc.normalize_transactions(self._app_raw)]
            combined = pd.concat(frames, ignore_index=True)
            deleted_ids = set(self._deleted["transaction_id"])
            combined = combined[~combined["transaction_id"].isin(deleted_ids)]
            combined = combined.drop_duplicates("transaction_id", keep="last")
            self._combined = combined.sort_values(
                ["date", "transaction_id"]).reset_index(drop=True)
        return self._combined

    def get_available_users(self):
        users = self.load_all_transactions()["user_id"].unique().tolist()
        return sorted(users, key=_natural_key)

    def get_user_transactions(self, user_id):
        df = self.load_all_transactions()
        return df[df["user_id"] == str(user_id)].copy()

    def _all_known_ids(self):
        return (set(self._master_raw["transaction_id"].astype(str))
                | set(self._app_raw["transaction_id"].astype(str)))

    # ------------------------------------------------------------- transactions
    def _clean_record(self, rec):
        cat_map = {c.lower(): c for c in config.ALL_CATEGORIES}
        pay_map = {p.lower(): p for p in config.PAYMENT_MODES}
        out = {k: str(rec.get(k, "")).strip() for k in config.TRANSACTION_COLUMNS}
        out["transaction_type"] = out["transaction_type"].lower()
        out["category"] = cat_map.get(out["category"].lower(), out["category"])
        out["payment_mode"] = pay_map.get(out["payment_mode"].lower(), out["payment_mode"])
        return out

    def add_transaction(self, user_id, date, transaction_type, category, amount,
                        payment_mode, location=""):
        rec = self._clean_record({
            "transaction_id": _next_id(self._all_known_ids(), "APP", 6),
            "user_id": user_id, "date": date, "transaction_type": transaction_type,
            "category": category, "amount": amount, "payment_mode": payment_mode,
            "location": location})
        ensure_valid(validate_transaction(
            rec, self._all_known_ids(), set(self.get_available_users())))
        rec["amount"] = f"{float(rec['amount']):.2f}"
        self._app_raw = pd.concat([self._app_raw, pd.DataFrame([rec])], ignore_index=True)
        _write_csv(self._app_raw, config.TRANSACTIONS_FILE)
        self._combined = None
        return rec["transaction_id"]

    def get_transaction(self, user_id, transaction_id):
        df = self.get_user_transactions(user_id)
        row = df[df["transaction_id"] == str(transaction_id)]
        return None if row.empty else row.iloc[0].to_dict()

    def edit_transaction(self, user_id, transaction_id, **changes):
        current = self.get_transaction(user_id, transaction_id)
        if current is None:
            raise ValidationError(["Transaction not found for this user."])
        rec = {k: current.get(k, "") for k in config.TRANSACTION_COLUMNS}
        rec["date"] = pd.Timestamp(rec["date"]).strftime(config.DATE_FORMAT)
        for key, value in changes.items():
            if key in ("transaction_id", "user_id", "original_transaction_id"):
                continue
            if key in rec:
                rec[key] = value
        rec = self._clean_record(rec)
        ensure_valid(validate_transaction(rec, is_edit=True,
                                          valid_users=set(self.get_available_users())))
        rec["amount"] = f"{float(rec['amount']):.2f}"
        in_app = rec["transaction_id"] in set(self._app_raw["transaction_id"].astype(str))
        if in_app:
            idx = self._app_raw.index[self._app_raw["transaction_id"] == rec["transaction_id"]][0]
            for k in config.TRANSACTION_COLUMNS:
                self._app_raw.at[idx, k] = rec[k]
            _write_csv(self._app_raw, config.TRANSACTIONS_FILE)
            self._combined = None
            return rec["transaction_id"]
        # Original-dataset record: keep original untouched, store a corrected copy.
        new_id = _next_id(self._all_known_ids(), "APP", 6)
        rec["original_transaction_id"] = rec["transaction_id"]
        rec["transaction_id"] = new_id
        self._mark_deleted(user_id, current["transaction_id"], save=False)
        self._app_raw = pd.concat([self._app_raw, pd.DataFrame([rec])], ignore_index=True)
        _write_csv(self._app_raw, config.TRANSACTIONS_FILE)
        _write_csv(self._deleted, config.DELETED_FILE)
        self._combined = None
        return new_id

    def _mark_deleted(self, user_id, transaction_id, save=True):
        row = {"transaction_id": str(transaction_id), "user_id": str(user_id),
               "deleted_at": _now()}
        self._deleted = pd.concat([self._deleted, pd.DataFrame([row])], ignore_index=True)
        if save:
            _write_csv(self._deleted, config.DELETED_FILE)

    def delete_transaction(self, user_id, transaction_id):
        if self.get_transaction(user_id, transaction_id) is None:
            raise ValidationError(["Transaction not found for this user."])
        self._mark_deleted(user_id, transaction_id)
        self._combined = None

    # ------------------------------------------------------------------ budgets
    def load_budgets(self, user_id):
        df = _read_csv(config.BUDGETS_FILE, config.BUDGET_COLUMNS)
        df = df[df["user_id"] == str(user_id)]
        budgets = []
        for budget_id, g in df.groupby("budget_id", sort=False):
            first = g.iloc[0]
            budgets.append({
                "budget_id": budget_id, "user_id": str(user_id),
                "month": first["month"], "income": float(first["income"]),
                "savings": float(first["savings"]),
                "allocations": {r["category"]: float(r["allocated_amount"])
                                for _, r in g.iterrows()},
                "created_at": first["created_at"]})
        return sorted(budgets, key=lambda b: b["month"])

    def get_budget(self, user_id, budget_id):
        return next((b for b in self.load_budgets(user_id)
                     if b["budget_id"] == budget_id), None)

    def _budget_rows(self, budget_id, user_id, month, income, allocations, savings,
                     created_at):
        return [{"budget_id": budget_id, "user_id": str(user_id), "month": month,
                 "income": f"{float(income):.2f}", "savings": f"{float(savings):.2f}",
                 "category": cat, "allocated_amount": f"{float(amt):.2f}",
                 "created_at": created_at} for cat, amt in allocations.items()]

    def save_budget(self, user_id, month, income, allocations, savings):
        ensure_valid(validate_budget(income, allocations, savings, month))
        if user_id not in self.get_available_users():
            raise ValidationError(["User ID does not exist."])
        if any(b["month"] == month for b in self.load_budgets(user_id)):
            raise ValidationError([f"A budget for {month} already exists. Edit it instead."])
        df = _read_csv(config.BUDGETS_FILE, config.BUDGET_COLUMNS)
        budget_id = _next_id(df["budget_id"], "B", 5)
        rows = self._budget_rows(budget_id, user_id, month, income, allocations,
                                 savings, _now())
        _write_csv(pd.concat([df, pd.DataFrame(rows)], ignore_index=True),
                   config.BUDGETS_FILE)
        return budget_id

    def update_budget(self, user_id, budget_id, income, allocations, savings):
        existing = self.get_budget(user_id, budget_id)
        if existing is None:
            raise ValidationError(["Budget not found for this user."])
        ensure_valid(validate_budget(income, allocations, savings, existing["month"]))
        df = _read_csv(config.BUDGETS_FILE, config.BUDGET_COLUMNS)
        keep = df[~((df["budget_id"] == budget_id) & (df["user_id"] == str(user_id)))]
        rows = self._budget_rows(budget_id, user_id, existing["month"], income,
                                 allocations, savings, existing["created_at"])
        _write_csv(pd.concat([keep, pd.DataFrame(rows)], ignore_index=True),
                   config.BUDGETS_FILE)

    def delete_budget(self, user_id, budget_id):
        if self.get_budget(user_id, budget_id) is None:
            raise ValidationError(["Budget not found for this user."])
        df = _read_csv(config.BUDGETS_FILE, config.BUDGET_COLUMNS)
        keep = df[~((df["budget_id"] == budget_id) & (df["user_id"] == str(user_id)))]
        _write_csv(keep, config.BUDGETS_FILE)

    # -------------------------------------------------------------------- goals
    def load_goals(self, user_id):
        df = _read_csv(config.GOALS_FILE, config.GOAL_COLUMNS)
        df = df[df["user_id"] == str(user_id)]
        return [{"goal_id": r["goal_id"], "user_id": r["user_id"],
                 "goal_name": r["goal_name"], "target_amount": float(r["target_amount"]),
                 "current_savings": float(r["current_savings"]),
                 "deadline": r["deadline"], "created_at": r["created_at"]}
                for _, r in df.iterrows()]

    def get_goal(self, user_id, goal_id):
        return next((g for g in self.load_goals(user_id) if g["goal_id"] == goal_id), None)

    def add_goal(self, user_id, name, target, current, deadline):
        ensure_valid(validate_goal(name, target, current, deadline, is_new=True))
        if user_id not in self.get_available_users():
            raise ValidationError(["User ID does not exist."])
        df = _read_csv(config.GOALS_FILE, config.GOAL_COLUMNS)
        goal_id = _next_id(df["goal_id"], "G", 5)
        row = {"goal_id": goal_id, "user_id": str(user_id), "goal_name": str(name).strip(),
               "target_amount": f"{float(target):.2f}",
               "current_savings": f"{float(current):.2f}",
               "deadline": parse_date(deadline).strftime(config.DATE_FORMAT),
               "created_at": _now()}
        _write_csv(pd.concat([df, pd.DataFrame([row])], ignore_index=True), config.GOALS_FILE)
        return goal_id

    def load_contributions(self, user_id, goal_id=None):
        df = _read_csv(config.SAVINGS_FILE, config.SAVINGS_COLUMNS)
        df = df[df["user_id"] == str(user_id)]
        if goal_id:
            df = df[df["goal_id"] == goal_id]
        return df.reset_index(drop=True)

    def add_contribution(self, user_id, goal_id, amount, date):
        goal = self.get_goal(user_id, goal_id)
        ensure_valid(validate_contribution(amount, date, goal))
        sdf = _read_csv(config.SAVINGS_FILE, config.SAVINGS_COLUMNS)
        cid = _next_id(sdf["contribution_id"], "C", 5)
        row = {"contribution_id": cid, "goal_id": goal_id, "user_id": str(user_id),
               "date": parse_date(date).strftime(config.DATE_FORMAT),
               "amount": f"{float(amount):.2f}"}
        _write_csv(pd.concat([sdf, pd.DataFrame([row])], ignore_index=True),
                   config.SAVINGS_FILE)
        gdf = _read_csv(config.GOALS_FILE, config.GOAL_COLUMNS)
        mask = (gdf["goal_id"] == goal_id) & (gdf["user_id"] == str(user_id))
        gdf.loc[mask, "current_savings"] = f"{goal['current_savings'] + float(amount):.2f}"
        _write_csv(gdf, config.GOALS_FILE)
        return cid

    # ---------------------------------------------------------------- forecasts
    def load_forecasts(self, user_id):
        df = _read_csv(config.FORECAST_FILE, config.FORECAST_COLUMNS)
        return df[df["user_id"] == str(user_id)].reset_index(drop=True)

    def save_forecast(self, user_id, forecast_month, predicted_expenses, income,
                      income_source, estimated_balance, model_name):
        rec = {"forecast_month": forecast_month, "predicted_expenses": predicted_expenses,
               "income": income, "income_source": income_source,
               "estimated_balance": estimated_balance}
        ensure_valid(validate_forecast_record(rec))
        df = _read_csv(config.FORECAST_FILE, config.FORECAST_COLUMNS)
        row = {"forecast_id": _next_id(df["forecast_id"], "F", 5),
               "user_id": str(user_id), "prediction_date": datetime.now().strftime("%Y-%m-%d"),
               "forecast_month": forecast_month,
               "predicted_expenses": f"{float(predicted_expenses):.2f}",
               "income": f"{float(income):.2f}", "income_source": income_source,
               "estimated_balance": f"{float(estimated_balance):.2f}",
               "model_name": model_name, "actual_expenses": "", "prediction_error": ""}
        _write_csv(pd.concat([df, pd.DataFrame([row])], ignore_index=True),
                   config.FORECAST_FILE)
        return row["forecast_id"]

    def update_forecast_actuals(self, user_id):
        """Fill actual expenses/error for forecasts whose month is now covered by data.
        The original prediction is never changed. Returns number of rows updated."""
        user_df = self.get_user_transactions(user_id)
        if user_df.empty:
            return 0
        last_month = user_df["month"].max()
        sums = calc.expenses_only(user_df).groupby("month")["amount"].sum()
        df = _read_csv(config.FORECAST_FILE, config.FORECAST_COLUMNS)
        updated = 0
        for idx, row in df.iterrows():
            if row["user_id"] != str(user_id) or row["actual_expenses"] != "":
                continue
            if row["forecast_month"] <= last_month:
                actual = float(sums.get(row["forecast_month"], 0.0))
                df.at[idx, "actual_expenses"] = f"{actual:.2f}"
                df.at[idx, "prediction_error"] = \
                    f"{float(row['predicted_expenses']) - actual:.2f}"
                updated += 1
        if updated:
            _write_csv(df, config.FORECAST_FILE)
        return updated
