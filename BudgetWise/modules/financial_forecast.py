"""Module 5 - Financial Forecast & Early Warning (console)."""
import numpy as np

from config import MIN_FORECAST_MONTHS, MAX_FORECAST_HORIZON
from models import expense_predictor as ep
from utils import calculations as calc
from utils import console as ui
from utils.validators import (ValidationError, validate_expected_income,
                              validate_forecast_horizon)

fmt = calc.format_currency
MODEL_NAME = "RandomForestRegressor(n=200)"


# ----------------------------------------------------------------- pure helpers
def estimate_income(df):
    """Historical-average income estimate (mean of the last 6 months)."""
    series = calc.monthly_series(df, "income")
    if series.empty or series.tail(6).sum() <= 0:
        return None
    return float(series.tail(6).mean())


def build_warnings(predicted, income, history, savings_target=None):
    """Each warning carries its reason and supporting figures."""
    warnings = []
    hist_avg = float(history.tail(12).mean()) if len(history) else 0.0
    if hist_avg > 0 and predicted > hist_avg * 1.25:
        warnings.append(f"Predicted expenses ({fmt(predicted)}) are "
                        f"{(predicted / hist_avg - 1) * 100:.0f}% above your 12-month "
                        f"average of {fmt(hist_avg)}.")
    balance = income - predicted
    if predicted > income:
        warnings.append(f"Predicted expenses ({fmt(predicted)}) may exceed expected income "
                        f"({fmt(income)}), giving an estimated balance of {fmt(balance)} "
                        "(negative).")
    elif savings_target and balance < savings_target:
        warnings.append(f"Estimated balance ({fmt(balance)}) is below your monthly savings "
                        f"target ({fmt(savings_target)}) - a shortfall of "
                        f"{fmt(savings_target - balance)}.")
    return warnings


def category_warnings(matrix):
    """Categories whose recent monthly spend rose sharply (shown once per forecast)."""
    warnings = []
    if len(matrix) >= 6:
        recent, earlier = matrix.tail(3).mean(), matrix.iloc[:-3].mean()
        for cat in matrix.columns:
            if earlier[cat] > 0 and recent[cat] >= 1.3 * earlier[cat] \
                    and recent[cat] - earlier[cat] >= 500:
                warnings.append(f"{cat} spending is rising: {fmt(recent[cat])}/month over the "
                                f"last 3 months vs {fmt(earlier[cat])}/month before "
                                f"(+{(recent[cat] / earlier[cat] - 1) * 100:.0f}%).")
    return warnings


def _history(data, user_id):
    df = data.get_user_transactions(user_id)
    return df, calc.monthly_series(df, "expense")


# ------------------------------------------------------------------- actions
def new_forecast(data, user_id):
    ui.header("NEW FORECAST")
    df, series = _history(data, user_id)
    if len(series) < MIN_FORECAST_MONTHS:
        print(f"  Only {len(series)} months of history; at least {MIN_FORECAST_MONTHS} are "
              "needed for a reliable forecast. No prediction made.")
        return
    horizon = ui.ask_int(f"Forecast horizon in months (1-{MAX_FORECAST_HORIZON})", 1,
                         MAX_FORECAST_HORIZON, default=1)
    if validate_forecast_horizon(horizon):
        return
    # Income: estimate or user-entered - always labelled honestly.
    hist_income = estimate_income(df)
    options = ["Enter my expected monthly income"]
    if hist_income:
        options.insert(0, f"Use historical average income ({fmt(hist_income)}) - an estimate")
    pick = ui.ask_choice("Income source", options)
    if hist_income and pick == 0:
        income, source, label = hist_income, "historical_average", "Estimated (historical average)"
    else:
        income = ui.ask_float("Expected monthly income", minimum=0.01)
        errors = validate_expected_income(income)
        if errors:
            print("  " + errors[0])
            return
        source, label = "user_provided", "User-provided (NOT an AI prediction)"
    budgets = data.load_budgets(user_id)
    target = budgets[-1]["savings"] if budgets else None
    if target:
        print(f"  Using savings target {fmt(target)} from your latest budget ({budgets[-1]['month']}).")

    try:
        preds = ep.forecast(series, horizon)
        evaluation = ep.evaluate(series)
    except Exception as exc:                                   # model failures must not crash the app
        print(f"  Forecast failed safely: {exc}")
        return
    matrix = calc.category_monthly_matrix(calc.expenses_only(df),
                                          [str(p) for p in calc.month_range(df)])
    ui.header("FORECAST RESULTS (estimates, not guarantees)")
    print(f"  Based on data up to {series.index[-1]}. Income: {label}\n")
    rows, saved = [], []
    for month, predicted in preds:
        balance = income - predicted
        rows.append((month, fmt(income), fmt(predicted), fmt(balance),
                     fmt(max(balance, 0)), fmt(max(-balance, 0))))
        saved.append((month, predicted, balance))
    ui.table(["Month", "Income", "Pred. expenses", "Est. balance", "Potential savings",
              "Shortfall"], rows)
    if horizon > 1:
        print("\n  Later months build on earlier predictions and are less reliable.")
    print("\n  Warnings:")
    any_warning = False
    for month, predicted, _b in saved:
        for w in build_warnings(predicted, income, series, target):
            any_warning = True
            print(f"   [{month}] {w}")
    for w in category_warnings(matrix):
        any_warning = True
        print(f"   [category] {w}")
    if not any_warning:
        print("   None - no financial risk detected for the forecast period.")
    print_evaluation(evaluation)
    if ui.confirm("\nSave these forecasts to history"):
        try:
            for month, predicted, balance in saved:
                fid = data.save_forecast(user_id, month, predicted, income, source,
                                         balance, MODEL_NAME)
                print(f"  Saved {fid} for {month}.")
        except ValidationError as e:
            print(f"  Not saved: {e}")


def print_evaluation(ev):
    ui.header("MODEL EVALUATION (chronological walk-forward)")
    if "error" in ev:
        print(f"  {ev['error']}")
        return
    print(f"  Tested on {len(ev['test_months'])} most recent months "
          f"({ev['test_months'][0]} to {ev['test_months'][-1]}); each month predicted using "
          "only earlier data.\n")
    ui.table(["Model", "MAE", "RMSE"],
             [("Random Forest", fmt(ev["random_forest"]["mae"]), fmt(ev["random_forest"]["rmse"])),
              ("Baseline: previous month", fmt(ev["baseline_previous_month"]["mae"]),
               fmt(ev["baseline_previous_month"]["rmse"])),
              ("Baseline: 3-month average", fmt(ev["baseline_moving_average"]["mae"]),
               fmt(ev["baseline_moving_average"]["rmse"]))])
    print(f"\n  {ev['verdict']}")


def model_evaluation(data, user_id):
    _df, series = _history(data, user_id)
    print_evaluation(ep.evaluate(series) if len(series) else {"error": "No expense history."})


def forecast_history(data, user_id):
    updated = data.update_forecast_actuals(user_id)
    hist = data.load_forecasts(user_id)
    ui.header("FORECAST HISTORY")
    if hist.empty:
        print("  No forecasts saved yet.")
        return
    if updated:
        print(f"  {updated} forecast(s) were compared with actual results.\n")
    rows = []
    for r in hist.itertuples():
        actual = fmt(float(r.actual_expenses)) if r.actual_expenses != "" else "pending"
        err = fmt(float(r.prediction_error)) if r.prediction_error != "" else "-"
        rows.append((r.forecast_id, r.forecast_month, fmt(float(r.predicted_expenses)), actual,
                     err, fmt(float(r.income)), r.income_source))
    ui.table(["ID", "Month", "Predicted", "Actual", "Error (pred-actual)", "Income", "Income source"],
             rows)
    done = hist[hist["actual_expenses"] != ""]
    if len(done):
        errs = np.abs(done["prediction_error"].astype(float))
        print(f"\n  Mean absolute error over {len(done)} completed forecast(s): {fmt(errs.mean())}")


def financial_forecast(data, user_id):
    data.update_forecast_actuals(user_id)
    actions = [("Create a new forecast", new_forecast), ("Model evaluation", model_evaluation),
               ("Forecast history & accuracy", forecast_history)]
    while True:
        ui.header(f"FINANCIAL FORECAST & EARLY WARNING  (user {user_id})")
        for i, (name, _) in enumerate(actions, 1):
            print(f"  {i}. {name}")
        print("  0. Back")
        choice = ui.ask_int("Choose", 0, len(actions))
        if choice == 0:
            return
        actions[choice - 1][1](data, user_id)
