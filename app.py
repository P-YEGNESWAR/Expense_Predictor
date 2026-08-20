import os
from datetime import datetime, date

from flask import Flask, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_user, logout_user, login_required, current_user

from config import Config
from extensions import db, login_manager, bcrypt
from models import User, Expense, Budget, DEFAULT_CATEGORIES
from ml.predictor import predict_next_month, evaluate_model_backtest


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    bcrypt.init_app(app)

    with app.app_context():
        db.create_all()

    register_routes(app)
    return app


def register_routes(app):

    # ---------------------------------------------------------------- auth
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            income = request.form.get("monthly_income", "0") or "0"

            if not name or not email or not password:
                flash("Please fill in all fields.", "danger")
                return render_template("register.html")

            if User.query.filter_by(email=email).first():
                flash("An account with that email already exists.", "danger")
                return render_template("register.html")

            hashed = bcrypt.generate_password_hash(password).decode("utf-8")
            user = User(name=name, email=email, password_hash=hashed,
                        monthly_income=float(income))
            db.session.add(user)
            db.session.commit()

            flash("Account created. Please log in.", "success")
            return redirect(url_for("login"))

        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            user = User.query.filter_by(email=email).first()

            if user and bcrypt.check_password_hash(user.password_hash, password):
                login_user(user, remember=True)
                return redirect(url_for("dashboard"))

            flash("Invalid email or password.", "danger")

        return render_template("login.html")

    @app.route("/logout")
    @login_required
    def logout():
        logout_user()
        return redirect(url_for("login"))

    # ----------------------------------------------------------- dashboard
    @app.route("/")
    @login_required
    def dashboard():
        expenses = Expense.query.filter_by(user_id=current_user.id).order_by(Expense.date.desc()).all()

        today = date.today()
        this_month_total = sum(e.amount for e in expenses if e.date.year == today.year and e.date.month == today.month)

        by_category = {}
        for e in expenses:
            if e.date.year == today.year and e.date.month == today.month:
                by_category[e.category] = by_category.get(e.category, 0) + e.amount

        budgets = {b.category: b.monthly_limit for b in Budget.query.filter_by(user_id=current_user.id).all()}

        prediction = predict_next_month(expenses, current_user.monthly_income)

        return render_template(
            "dashboard.html",
            expenses=expenses[:8],
            this_month_total=this_month_total,
            by_category=by_category,
            budgets=budgets,
            prediction=prediction,
            total_expenses_count=len(expenses),
        )

    # ------------------------------------------------------------ expenses
    @app.route("/expenses")
    @login_required
    def expenses_list():
        page = request.args.get("page", 1, type=int)
        pagination = (Expense.query.filter_by(user_id=current_user.id)
                      .order_by(Expense.date.desc())
                      .paginate(page=page, per_page=15, error_out=False))
        return render_template("expenses.html", pagination=pagination, categories=DEFAULT_CATEGORIES)

    @app.route("/expenses/add", methods=["GET", "POST"])
    @login_required
    def add_expense():
        if request.method == "POST":
            try:
                category = request.form.get("category", "Other")
                amount = float(request.form.get("amount", 0))
                description = request.form.get("description", "").strip()
                date_str = request.form.get("date")
                exp_date = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else date.today()

                if amount <= 0:
                    flash("Amount must be greater than zero.", "danger")
                    return render_template("add_expense.html", categories=DEFAULT_CATEGORIES)

                expense = Expense(user_id=current_user.id, category=category, amount=amount,
                                   description=description, date=exp_date)
                db.session.add(expense)
                db.session.commit()
                flash("Expense added.", "success")
                return redirect(url_for("expenses_list"))
            except ValueError:
                flash("Please enter a valid amount and date.", "danger")

        return render_template("add_expense.html", categories=DEFAULT_CATEGORIES, today=date.today().isoformat())

    @app.route("/expenses/<int:expense_id>/delete", methods=["POST"])
    @login_required
    def delete_expense(expense_id):
        expense = Expense.query.filter_by(id=expense_id, user_id=current_user.id).first_or_404()
        db.session.delete(expense)
        db.session.commit()
        flash("Expense deleted.", "info")
        return redirect(url_for("expenses_list"))

    # ------------------------------------------------------------- budgets
    @app.route("/budgets", methods=["GET", "POST"])
    @login_required
    def budgets():
        if request.method == "POST":
            category = request.form.get("category")
            limit = float(request.form.get("monthly_limit", 0))
            budget = Budget.query.filter_by(user_id=current_user.id, category=category).first()
            if budget:
                budget.monthly_limit = limit
            else:
                budget = Budget(user_id=current_user.id, category=category, monthly_limit=limit)
                db.session.add(budget)
            db.session.commit()
            flash(f"Budget for {category} set to ₹{limit:,.0f}.", "success")
            return redirect(url_for("budgets"))

        existing = {b.category: b.monthly_limit for b in Budget.query.filter_by(user_id=current_user.id).all()}

        today = date.today()
        spend_this_month = {}
        for e in Expense.query.filter_by(user_id=current_user.id).all():
            if e.date.year == today.year and e.date.month == today.month:
                spend_this_month[e.category] = spend_this_month.get(e.category, 0) + e.amount

        return render_template("budgets.html", categories=DEFAULT_CATEGORIES, existing=existing,
                                spend_this_month=spend_this_month)

    # ---------------------------------------------------------- predictions
    @app.route("/predictions")
    @login_required
    def predictions():
        expenses = Expense.query.filter_by(user_id=current_user.id).all()
        result = predict_next_month(expenses, current_user.monthly_income)
        backtest = evaluate_model_backtest(expenses)
        return render_template("predictions.html", prediction=result, backtest=backtest)

    @app.route("/api/predictions")
    @login_required
    def api_predictions():
        expenses = Expense.query.filter_by(user_id=current_user.id).all()
        return jsonify(predict_next_month(expenses, current_user.monthly_income))

    # ------------------------------------------------------------- errors
    @app.errorhandler(404)
    def not_found(e):
        return render_template("404.html"), 404


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
