"""Centralized validation. Every function returns a list of error strings
(empty list = valid). Use ensure_valid() to raise ValidationError."""
import math
import re
from datetime import date, datetime

from config import (ALL_CATEGORIES, DATE_FORMAT, EXPENSE_CATEGORIES,
                    INCOME_CATEGORIES, MAX_FORECAST_HORIZON, PAYMENT_MODES)

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
TOLERANCE = 0.005


class ValidationError(ValueError):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def ensure_valid(errors):
    if errors:
        raise ValidationError(errors)


def _number(value):
    """Return finite float or None."""
    try:
        if isinstance(value, bool):
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value).strip(), DATE_FORMAT).date()
    except ValueError:
        return None


# --- Transactions --------------------------------------------------------------
def validate_transaction(rec, existing_ids=(), valid_users=None, is_edit=False):
    errors = []
    for field in ("transaction_id", "user_id", "date", "transaction_type",
                  "category", "amount", "payment_mode"):
        if str(rec.get(field, "")).strip() == "":
            errors.append(f"{field} is required.")
    if errors:
        return errors
    if not is_edit and str(rec["transaction_id"]).strip() in set(existing_ids):
        errors.append("Transaction ID already exists.")
    if valid_users is not None and str(rec["user_id"]).strip() not in valid_users:
        errors.append("User ID does not exist.")
    if parse_date(rec["date"]) is None:
        errors.append(f"Date must be a valid date in {DATE_FORMAT} format.")
    amount = _number(rec["amount"])
    if amount is None:
        errors.append("Amount must be a finite number.")
    elif amount <= 0:
        errors.append("Amount must be greater than zero.")
    ttype = str(rec["transaction_type"]).strip().lower()
    if ttype not in ("income", "expense"):
        errors.append("Transaction type must be income or expense.")
    category = str(rec["category"]).strip()
    if category not in ALL_CATEGORIES:
        errors.append(f"Category '{category}' is not permitted.")
    elif ttype == "income" and category not in INCOME_CATEGORIES:
        errors.append(f"'{category}' is not an income category.")
    elif ttype == "expense" and category not in EXPENSE_CATEGORIES:
        errors.append(f"'{category}' is not an expense category.")
    if str(rec["payment_mode"]).strip() not in PAYMENT_MODES:
        errors.append("Payment method is not valid.")
    return errors


# --- Budgets -------------------------------------------------------------------
def validate_budget(income, allocations, savings, month):
    errors = []
    inc = _number(income)
    sav = _number(savings)
    if inc is None or inc <= 0:
        errors.append("Monthly income must be a number greater than zero.")
    if sav is None or sav < 0:
        errors.append("Savings allocation cannot be negative.")
    if not isinstance(month, str) or not MONTH_RE.match(month):
        errors.append("Budget month must follow the YYYY-MM format.")
    total = 0.0
    if not isinstance(allocations, dict) or not allocations:
        errors.append("At least one category allocation is required.")
    else:
        for cat, amount in allocations.items():
            if cat not in EXPENSE_CATEGORIES:
                errors.append(f"Category '{cat}' is not permitted.")
            value = _number(amount)
            if value is None or value < 0:
                errors.append(f"Allocation for {cat} must be a non-negative number.")
            else:
                total += value
    if inc is not None and inc > 0 and sav is not None and sav >= 0 and not errors:
        if total + sav > inc + TOLERANCE:
            errors.append(
                f"Total allocations plus savings ({total + sav:,.0f}) exceed "
                f"income ({inc:,.0f}).")
    return errors


# --- Goals -----------------------------------------------------------------------
def validate_goal(name, target, current, deadline, is_new=True, today=None):
    errors = []
    today = today or date.today()
    if not str(name or "").strip():
        errors.append("Goal name cannot be empty.")
    tgt = _number(target)
    cur = _number(current)
    if tgt is None or tgt <= 0:
        errors.append("Target amount must be greater than zero.")
    if cur is None or cur < 0:
        errors.append("Current saved amount cannot be negative.")
    elif tgt is not None and tgt > 0 and cur > tgt + TOLERANCE:
        errors.append("Current saved amount cannot exceed the target amount.")
    dl = parse_date(deadline)
    if dl is None:
        errors.append(f"Deadline must be a valid date ({DATE_FORMAT}).")
    elif is_new and dl <= today:
        errors.append("Deadline must be in the future.")
    return errors


def validate_contribution(amount, contribution_date, goal):
    errors = []
    if not goal:
        return ["Goal ID does not exist for this user."]
    amt = _number(amount)
    if amt is None or amt <= 0:
        errors.append("Contribution amount must be a positive number.")
    if parse_date(contribution_date) is None:
        errors.append(f"Contribution date must be a valid date ({DATE_FORMAT}).")
    if amt is not None and amt > 0:
        remaining = float(goal["target_amount"]) - float(goal["current_savings"])
        if amt > remaining + TOLERANCE:
            errors.append(
                f"Contribution exceeds the remaining goal amount ({remaining:,.0f}).")
    return errors


# --- Analysis / forecast -----------------------------------------------------------
def check_min_observations(count, minimum, what):
    if count < minimum:
        return [f"Not enough data for {what}: {count} available, at least {minimum} needed."]
    return []


def validate_expected_income(value):
    number = _number(value)
    if number is None or number <= 0:
        return ["Expected income must be a finite number greater than zero."]
    return []


def validate_forecast_horizon(horizon):
    if isinstance(horizon, bool) or not isinstance(horizon, int) \
            or not 1 <= horizon <= MAX_FORECAST_HORIZON:
        return [f"Forecast horizon must be a whole number from 1 to {MAX_FORECAST_HORIZON}."]
    return []


def validate_forecast_record(rec):
    errors = []
    if not MONTH_RE.match(str(rec.get("forecast_month", ""))):
        errors.append("Forecast month must follow YYYY-MM.")
    for field in ("predicted_expenses", "income"):
        if _number(rec.get(field)) is None:
            errors.append(f"{field} must be a finite number.")
    if _number(rec.get("estimated_balance")) is None:
        errors.append("estimated_balance must be a finite number.")
    if rec.get("income_source") not in ("model_prediction", "historical_average",
                                         "user_provided"):
        errors.append("Income source must be identified.")
    return errors
