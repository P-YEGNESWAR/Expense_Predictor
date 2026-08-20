"""
Populate a demo account with ~6 months of realistic, semi-random expense
history so you can see predictions and charts working immediately.

Usage:
    python seed_demo_data.py
"""
import random
from datetime import date, timedelta

from app import create_app
from extensions import db, bcrypt
from models import User, Expense, Budget

DEMO_EMAIL = "demo@ledger.app"
DEMO_PASSWORD = "demo1234"

CATEGORY_PROFILES = {
    "Food & Dining": (3000, 6000, 0.05),
    "Groceries": (4000, 7000, 0.02),
    "Transportation": (1500, 3000, 0.0),
    "Housing & Rent": (12000, 12000, 0.0),
    "Utilities": (1800, 2600, 0.03),
    "Entertainment": (800, 2500, 0.08),
    "Shopping": (1000, 5000, 0.10),
    "Healthcare": (500, 2000, 0.0),
}


def month_start(months_ago, base=None):
    base = base or date.today().replace(day=1)
    y, m = base.year, base.month
    for _ in range(months_ago):
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    return date(y, m, 1)


def random_day_in_month(month_date):
    day = random.randint(1, 27)
    return month_date.replace(day=day)


def main():
    app = create_app()
    with app.app_context():
        user = User.query.filter_by(email=DEMO_EMAIL).first()
        if not user:
            hashed = bcrypt.generate_password_hash(DEMO_PASSWORD).decode("utf-8")
            user = User(name="Demo User", email=DEMO_EMAIL, password_hash=hashed, monthly_income=60000)
            db.session.add(user)
            db.session.commit()
            print(f"Created demo user: {DEMO_EMAIL} / {DEMO_PASSWORD}")
        else:
            print("Demo user already exists, adding more history.")

        months_back = 6
        for i in range(months_back, 0, -1):
            m_date = month_start(i)
            trend_factor = 1 + (months_back - i) * 0.015  # gentle overall upward drift
            for category, (lo, hi, growth) in CATEGORY_PROFILES.items():
                # 1-3 transactions per category per month
                for _ in range(random.randint(1, 3)):
                    base_amt = random.uniform(lo, hi) / random.randint(1, 3)
                    amt = round(base_amt * trend_factor * (1 + growth * (months_back - i)), 2)
                    db.session.add(Expense(
                        user_id=user.id,
                        category=category,
                        amount=amt,
                        description="",
                        date=random_day_in_month(m_date),
                    ))

        if not Budget.query.filter_by(user_id=user.id).first():
            for category, (lo, hi, _) in CATEGORY_PROFILES.items():
                db.session.add(Budget(user_id=user.id, category=category, monthly_limit=hi * 1.8))

        db.session.commit()
        print("Seed complete. Log in with the demo account to explore the app.")


if __name__ == "__main__":
    main()
