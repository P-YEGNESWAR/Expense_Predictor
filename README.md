# Ledger · ML — Financial Expense Prediction & Management System

A Flask web app for tracking personal expenses, setting category budgets,
and forecasting next month's spending with a small ML model built on
scikit-learn.

## Stack
- **Backend:** Flask, Flask-Login, Flask-Bcrypt
- **Database:** MySQL via SQLAlchemy + PyMySQL (SQLite fallback for quick demos)
- **ML:** scikit-learn (Linear Regression trend model + weighted moving-average
  fallback for new users), pandas/numpy for the monthly aggregation
- **Frontend:** Jinja2 templates, vanilla CSS, Chart.js for charts

## Features
- Register / log in (passwords hashed with bcrypt)
- Add, list, and delete expenses by category, amount, date, description
- Set a monthly budget per category and see progress vs. actual spend
- Dashboard: this month's total, predicted next month's total, recent entries, history chart
- Predictions page: per-category forecast, trend badges (rising/falling/stable),
  confidence level, and a simple backtest that shows how accurate the model
  was on your most recent month
- `/api/predictions` JSON endpoint if you want to consume forecasts elsewhere

## How the prediction model works
For each user, expenses are aggregated into a monthly time series (overall
and per category).

- If a category has **4+ months** of history, a `LinearRegression` model is
  fit on the month index to capture the trend, blended 60/40 with the
  3-month moving average to reduce noise from single-month spikes.
- If there's **less than 4 months** of history, a weighted moving average
  (recent months weighted higher) is used instead, so brand-new users still
  get a reasonable number rather than an error.
- Categories whose forecast is >15% above their historical average are
  flagged as "rising" and surfaced as alerts. If the predicted total is
  close to or exceeds monthly income, that's flagged too.

This logic lives entirely in `ml/predictor.py` and is retrained from the
database on every request — no model file to manage, since expense data
changes constantly. (If you want a persisted/heavier model, that's the file
to extend — e.g. swap in `RandomForestRegressor` with lag features.)

## Setup

1. **Clone/copy the project, then create a virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate      # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Configure the database.**
   Copy `.env.example` to `.env` and fill in your MySQL credentials:
   ```bash
   cp .env.example .env
   ```
   Then create the database (Flask will create the tables automatically on
   first run, but you can also run `database/schema.sql` manually):
   ```sql
   CREATE DATABASE expense_predictor CHARACTER SET utf8mb4;
   ```

   **No MySQL handy?** Set `USE_SQLITE=1` in `.env` and the app will use a
   local SQLite file instead — good for quickly trying it out.

3. **Run the app:**
   ```bash
   python app.py
   ```
   Visit http://localhost:5000

4. **(Optional) Load demo data** so the dashboard and predictions have
   something to show right away:
   ```bash
   python seed_demo_data.py
   ```
   Then log in with `demo@ledger.app` / `demo1234`.

## Project structure
```
expense_predictor/
├── app.py                 # Flask app factory + all routes
├── config.py               # Env-based configuration
├── extensions.py           # db / login_manager / bcrypt instances
├── models.py                # User, Expense, Budget (SQLAlchemy models)
├── ml/
│   └── predictor.py         # Forecast logic (LinearRegression + fallback)
├── database/
│   └── schema.sql           # Reference MySQL schema
├── templates/                # Jinja2 HTML templates
├── static/css/style.css      # Design system + components
├── seed_demo_data.py         # Populates a demo account with sample history
├── requirements.txt
└── .env.example
```

## Notes / possible extensions
- Add CSV export/import of expenses
- Swap the linear model for `RandomForestRegressor` once you have users
  with a year+ of data and want to capture seasonality
- Add email/SMS alerts when predicted spend crosses a budget threshold
- Add multi-currency support
