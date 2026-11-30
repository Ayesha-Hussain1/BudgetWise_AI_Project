"""Random Forest expense forecasting with chronological (walk-forward) evaluation."""
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from config import MIN_FORECAST_MONTHS

LAGS = 3


def _features(values, periods, i):
    """Features for predicting month i using ONLY months before i (no leakage)."""
    prev = values[i - LAGS:i][::-1]                      # lag1, lag2, lag3
    month = periods[i].month
    return [prev[0], prev[1], prev[2], float(np.mean(prev)),
            np.sin(2 * np.pi * month / 12), np.cos(2 * np.pi * month / 12)]


def _dataset(values, periods):
    idx = range(LAGS, len(values))
    X = np.array([_features(values, periods, i) for i in idx])
    y = np.array([values[i] for i in idx])
    return X, y


def _model():
    return RandomForestRegressor(n_estimators=200, min_samples_leaf=2, random_state=42)


def _metrics(actual, pred):
    actual, pred = np.asarray(actual, float), np.asarray(pred, float)
    return {"mae": float(np.mean(np.abs(actual - pred))),
            "rmse": float(np.sqrt(np.mean((actual - pred) ** 2)))}


def evaluate(series):
    """Walk-forward evaluation. series: monthly expenses indexed by 'YYYY-MM'.
    Returns dict or {'error': msg} when data is insufficient."""
    n = len(series)
    if n < MIN_FORECAST_MONTHS:
        return {"error": f"Only {n} months of history; at least {MIN_FORECAST_MONTHS} "
                         "are needed for a meaningful evaluation."}
    values = series.to_numpy(float)
    periods = pd.PeriodIndex(series.index, freq="M")
    rows = n - LAGS
    n_test = min(6, max(3, rows // 4))
    test_idx = list(range(n - n_test, n))
    actual, rf, prev, ma = [], [], [], []
    for i in test_idx:
        train_idx = range(LAGS, i)                      # only months strictly before i
        X = np.array([_features(values, periods, j) for j in train_idx])
        y = np.array([values[j] for j in train_idx])
        m = _model().fit(X, y)
        rf.append(float(m.predict(np.array([_features(values, periods, i)]))[0]))
        prev.append(values[i - 1])
        ma.append(float(np.mean(values[i - 3:i])))
        actual.append(values[i])
    result = {"test_months": [series.index[i] for i in test_idx], "n_train_min": rows - n_test,
              "random_forest": _metrics(actual, rf),
              "baseline_previous_month": _metrics(actual, prev),
              "baseline_moving_average": _metrics(actual, ma)}
    base = min((result["baseline_previous_month"], result["baseline_moving_average"]),
               key=lambda m: m["rmse"])
    r = result["random_forest"]
    if r["mae"] < base["mae"] and r["rmse"] < base["rmse"]:
        result["verdict"] = "Random Forest beat the best baseline on both MAE and RMSE."
    elif r["mae"] >= base["mae"] and r["rmse"] >= base["rmse"]:
        result["verdict"] = ("Random Forest did NOT beat the best simple baseline; "
                             "treat its forecast with extra caution.")
    else:
        result["verdict"] = "Mixed result: Random Forest beat the best baseline on only one metric."
    return result


def forecast(series, horizon):
    """Recursive multi-step forecast. Returns list of (month 'YYYY-MM', value)."""
    values = list(series.to_numpy(float))
    periods = list(pd.PeriodIndex(series.index, freq="M"))
    X, y = _dataset(np.array(values), pd.PeriodIndex(periods))
    model = _model().fit(X, y)
    out = []
    for _ in range(horizon):
        nxt = periods[-1] + 1
        periods.append(nxt)
        values.append(0.0)                                # placeholder, not used as a feature
        pred = float(model.predict(np.array(
            [_features(np.array(values), pd.PeriodIndex(periods), len(values) - 1)]))[0])
        pred = max(pred, 0.0)
        values[-1] = pred
        out.append((str(nxt), pred))
    return out
