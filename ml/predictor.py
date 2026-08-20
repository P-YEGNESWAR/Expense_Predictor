"""
Expense prediction engine.

Approach
--------
For each user we build a monthly time series of spending (overall, and
per-category). We then forecast next month's amount using:

  * Linear Regression on the month index, when there is enough history
    (>= MIN_MONTHS_FOR_TREND_MODEL months) -- captures rising/falling trend.
  * A weighted moving average fallback when history is short, so new users
    still get a sensible prediction instead of an error.

We also flag categories that are trending well above their historical
average ("overspending risk") and compare the predicted total against the
user's monthly income / budgets.
"""
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

MIN_MONTHS_FOR_TREND_MODEL = 4


def _expenses_to_frame(expenses):
    """expenses: list of Expense ORM objects -> monthly-aggregated DataFrame."""
    if not expenses:
        return pd.DataFrame(columns=["year", "month", "category", "amount"])

    rows = [{"date": e.date, "category": e.category, "amount": e.amount} for e in expenses]
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    return df


def _monthly_series(df, category=None):
    """Return a Series indexed by a monotonic month index (0,1,2,...) of totals."""
    d = df if category is None else df[df["category"] == category]
    if d.empty:
        return pd.Series(dtype=float)

    grouped = d.groupby([d["date"].dt.to_period("M")])["amount"].sum().sort_index()
    grouped.index = grouped.index.to_timestamp()
    return grouped


def _forecast_series(series, min_months=MIN_MONTHS_FOR_TREND_MODEL):
    """Forecast the next value of a monthly series. Returns (prediction, method, confidence)."""
    n = len(series)
    if n == 0:
        return 0.0, "no_data", "low"

    values = series.values.astype(float)

    if n < min_months:
        # weighted moving average - recent months count more
        weights = np.arange(1, n + 1)
        prediction = float(np.average(values, weights=weights))
        confidence = "low" if n < 3 else "medium"
        return max(prediction, 0.0), "moving_average", confidence

    X = np.arange(n).reshape(-1, 1)
    y = values

    model = LinearRegression()
    model.fit(X, y)
    trend_pred = model.predict([[n]])[0]

    # Blend with a short moving average to dampen noisy single-month spikes
    recent_avg = float(np.mean(values[-3:]))
    prediction = 0.6 * trend_pred + 0.4 * recent_avg

    confidence = "high" if n >= 6 else "medium"
    return max(float(prediction), 0.0), "linear_trend", confidence


def predict_next_month(expenses, monthly_income=0.0):
    """
    Main entry point. Returns a dict with:
      - total: predicted overall spending next month
      - by_category: {category: {prediction, method, confidence, avg_past, trend}}
      - alerts: list of human-readable risk messages
      - history: monthly totals for charting {month_label: amount}
    """
    df = _expenses_to_frame(expenses)
    if df.empty:
        return {
            "total": 0.0,
            "by_category": {},
            "alerts": ["Not enough expense history yet. Add a few expenses to unlock predictions."],
            "history": {},
        }

    overall_series = _monthly_series(df)
    total_pred, total_method, total_conf = _forecast_series(overall_series)

    by_category = {}
    alerts = []

    for category in sorted(df["category"].unique()):
        cat_series = _monthly_series(df, category)
        pred, method, conf = _forecast_series(cat_series)
        avg_past = float(cat_series.mean()) if len(cat_series) else 0.0
        trend = "rising" if avg_past and pred > avg_past * 1.15 else (
            "falling" if avg_past and pred < avg_past * 0.85 else "stable"
        )
        by_category[category] = {
            "prediction": round(pred, 2),
            "method": method,
            "confidence": conf,
            "avg_past": round(avg_past, 2),
            "trend": trend,
        }
        if trend == "rising" and avg_past > 0:
            alerts.append(
                f"{category} spending is trending up — predicted ₹{pred:,.0f} next month "
                f"vs a past average of ₹{avg_past:,.0f}."
            )

    if monthly_income and total_pred > 0.9 * monthly_income:
        alerts.append(
            f"Predicted total spending (₹{total_pred:,.0f}) is close to or exceeds your "
            f"monthly income (₹{monthly_income:,.0f}). Consider reviewing your budget."
        )

    history = {ts.strftime("%b %Y"): round(float(v), 2) for ts, v in overall_series.items()}

    return {
        "total": round(total_pred, 2),
        "total_method": total_method,
        "total_confidence": total_conf,
        "by_category": by_category,
        "alerts": alerts,
        "history": history,
    }


def evaluate_model_backtest(expenses):
    """
    Simple backtest: for users with >= 5 months of history, hold out the
    last month, predict it from the rest, and report MAE. Used on an
    optional /predictions 'model quality' panel. Returns None if not enough data.
    """
    df = _expenses_to_frame(expenses)
    series = _monthly_series(df)
    if len(series) < 5:
        return None

    train, actual = series.iloc[:-1], series.iloc[-1]
    pred, _, _ = _forecast_series(train)
    mae = abs(pred - actual)
    return {
        "predicted": round(float(pred), 2),
        "actual": round(float(actual), 2),
        "absolute_error": round(float(mae), 2),
    }
