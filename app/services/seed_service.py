"""Default categories, payment methods, initial user bootstrap, and demo data service."""

from __future__ import annotations

from datetime import date, timedelta

from app.extensions import db
from app.models import (
    Budget,
    Category,
    PaymentMethod,
    Tracker,
    Transaction,
    User,
    UserSettings,
)
from app.utils.dates import today_ist

DEFAULT_EXPENSE_CATEGORIES = [
    ("Food", "#f97316", "utensils", True),
    ("Rent", "#8b5cf6", "home", False),
    ("Groceries", "#22c55e", "shopping-basket", False),
    ("Transportation", "#3b82f6", "car", True),
    ("Shopping", "#ec4899", "shopping-bag", True),
    ("Entertainment", "#a855f7", "film", False),
    ("Electricity", "#eab308", "zap", False),
    ("Internet", "#06b6d4", "wifi", False),
    ("Medical", "#ef4444", "heart-pulse", False),
    ("Education", "#0ea5e9", "graduation-cap", False),
    ("Travel", "#14b8a6", "plane", True),
    ("Subscriptions", "#6366f1", "repeat", False),
    ("Personal care", "#f43f5e", "sparkles", False),
    ("Accommodation", "#0284c7", "bed", True),
    ("Tickets", "#d946ef", "ticket", True),
    ("Activities", "#10b981", "compass", True),
    ("Local transport", "#2563eb", "bus", True),
    ("Emergency", "#dc2626", "shield-alert", True),
    ("Other", "#64748b", "tag", True),
]

DEFAULT_INCOME_CATEGORIES = [
    ("Salary", "#10b981", "briefcase"),
    ("Freelance", "#06b6d4", "laptop"),
    ("Business", "#6366f1", "building-2"),
    ("Interest", "#eab308", "percent"),
    ("Gifts", "#ec4899", "gift"),
    ("Other", "#64748b", "plus-circle"),
]

DEFAULT_PAYMENT_METHODS = [
    ("UPI", "upi", "smartphone"),
    ("Cash", "cash", "banknote"),
    ("Bank transfer", "bank_transfer", "landmark"),
    ("Debit card", "debit_card", "credit-card"),
    ("Credit card", "credit_card", "credit-card"),
    ("Other", "other", "wallet"),
]


def ensure_user_defaults(user: User) -> None:
    """Create default settings, categories, and payment methods for a user if missing."""
    if not user.settings:
        settings = UserSettings(
            user_id=user.id,
            currency_code="INR",
            currency_symbol="₹",
            date_format="%d-%m-%Y",
            timezone="Asia/Kolkata",
            theme="dark",
        )
        db.session.add(settings)

    existing_cats = {
        (c.name.lower(), c.category_type): c
        for c in Category.query.filter_by(user_id=user.id, parent_id=None).all()
    }
    for name, color, icon, is_trip in DEFAULT_EXPENSE_CATEGORIES:
        if (name.lower(), "expense") not in existing_cats:
            db.session.add(
                Category(
                    user_id=user.id,
                    name=name,
                    category_type="expense",
                    color=color,
                    icon=icon,
                    is_default=True,
                    is_trip_category=is_trip,
                )
            )

    for name, color, icon in DEFAULT_INCOME_CATEGORIES:
        if (name.lower(), "income") not in existing_cats:
            db.session.add(
                Category(
                    user_id=user.id,
                    name=name,
                    category_type="income",
                    color=color,
                    icon=icon,
                    is_default=True,
                    is_trip_category=False,
                )
            )

    existing_pms = {
        pm.code for pm in PaymentMethod.query.filter_by(user_id=user.id).all()
    }
    for name, code, icon in DEFAULT_PAYMENT_METHODS:
        if code not in existing_pms:
            db.session.add(
                PaymentMethod(
                    user_id=user.id,
                    name=name,
                    code=code,
                    icon=icon,
                    is_default=True,
                    is_active=True,
                )
            )

    db.session.commit()


def bootstrap_default_user(app) -> User | None:
    """Create the initial personal account only when the database has no users."""
    if User.query.count() > 0:
        first_user = User.query.order_by(User.id.asc()).first()
        if first_user:
            ensure_user_defaults(first_user)
        return first_user

    username = app.config.get("DEFAULT_ADMIN_USERNAME", "sakthi")
    password = app.config.get("DEFAULT_ADMIN_PASSWORD", "ChangeMeNow123!")
    full_name = app.config.get("DEFAULT_ADMIN_FULLNAME", "Personal Account")

    user = User(username=username, full_name=full_name, email=None)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    ensure_user_defaults(user)
    return user


def _tx_code(seq: int, tx_date: date) -> str:
    return f"TXN-{tx_date.strftime('%Y%m%d')}-DEMO{seq:03d}"


def seed_demo_data(user: User) -> dict[str, int]:
    """Generate realistic INR demonstration records (clearly flagged is_demo=True).

    Idempotent: if demo records already exist for this user, returns existing counts
    without duplicating them or modifying real financial records.
    """
    ensure_user_defaults(user)

    existing_demo_tx = Transaction.query.filter_by(user_id=user.id, is_demo=True).count()
    if existing_demo_tx > 0:
        return {
            "trackers": Tracker.query.filter_by(user_id=user.id, is_demo=True).count(),
            "transactions": existing_demo_tx,
            "budgets": Budget.query.filter_by(user_id=user.id, is_demo=True).count(),
            "already_present": 1,
        }

    cats = {
        (c.name, c.category_type): c
        for c in Category.query.filter_by(user_id=user.id, parent_id=None).all()
    }
    pms = {pm.code: pm for pm in PaymentMethod.query.filter_by(user_id=user.id).all()}
    ref = today_ist()
    month_start = ref.replace(day=1)
    prev_month_end = month_start - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)

    # 1. Create realistic independent trackers (including 2 trips)
    delhi_trip = Tracker(
        user_id=user.id,
        name="Delhi & Agra Heritage Trip",
        tracker_type="trip",
        description="5-day cultural and food trip to Delhi and Agra.",
        destination="New Delhi & Agra",
        start_date=max(month_start, ref - timedelta(days=12)),
        end_date=max(month_start, ref - timedelta(days=8)),
        planned_budget_paise=35000_00,  # ₹35,000
        status="completed",
        color="#0ea5e9",
        icon="plane",
        notes="Booked flights early; Taj Mahal tickets online.",
        is_demo=True,
    )
    coorg_trip = Tracker(
        user_id=user.id,
        name="Coorg Weekend Escape",
        tracker_type="trip",
        description="Coffee estate stay and road trip with friends.",
        destination="Madikeri, Coorg",
        start_date=ref - timedelta(days=3),
        end_date=ref + timedelta(days=1),
        planned_budget_paise=18000_00,  # ₹18,000
        status="active",
        color="#10b981",
        icon="mountain",
        notes="Split fuel and homestay.",
        is_demo=True,
    )
    birthday_event = Tracker(
        user_id=user.id,
        name="Birthday Celebration",
        tracker_type="event",
        description="Family dinner, cake, and gifts.",
        start_date=month_start + timedelta(days=2),
        end_date=month_start + timedelta(days=4),
        planned_budget_paise=12000_00,  # ₹12,000
        status="active",
        color="#ec4899",
        icon="cake",
        notes="Dinner at Dakshin Pavilion.",
        is_demo=True,
    )
    db.session.add_all([delhi_trip, coorg_trip, birthday_event])
    db.session.flush()

    # 2. Create transactions across previous month and current month
    sample_records = [
        # Previous month income & core bills
        (prev_month_start + timedelta(days=1), "income", 85000_00, ("Salary", "income"), "Monthly Salary Credit", "bank_transfer", "Employer Payroll", "", None),
        (prev_month_start + timedelta(days=4), "expense", 18500_00, ("Rent", "expense"), "Apartment Monthly Rent", "bank_transfer", "Prestige Residency", "Monthly rent", None),
        (prev_month_start + timedelta(days=7), "expense", 4250_00, ("Groceries", "expense"), "Monthly Provisions & Vegetables", "upi", "BigBasket", "", None),
        (prev_month_start + timedelta(days=11), "expense", 2180_00, ("Electricity", "expense"), "BESCOM Electricity Bill", "upi", "BESCOM", "", None),
        (prev_month_start + timedelta(days=14), "expense", 999_00, ("Internet", "expense"), "Fiber Broadband Plan", "credit_card", "ACT Fibernet", "", None),
        (prev_month_start + timedelta(days=18), "expense", 1450_00, ("Medical", "expense"), "Pharmacy & Vitamins", "debit_card", "Apollo Pharmacy", "", None),
        (prev_month_start + timedelta(days=22), "income", 14500_00, ("Freelance", "income"), "UI Consulting Milestone", "bank_transfer", "Client Studio", "", None),
        # Current month income & regular personal expenses
        (month_start, "income", 88000_00, ("Salary", "income"), "Monthly Salary Credit", "bank_transfer", "Employer Payroll", "Regular monthly pay", None),
        (month_start + timedelta(days=1), "income", 1200_00, ("Interest", "income"), "Savings Account Quarterly Interest", "bank_transfer", "HDFC Bank", "", None),
        (month_start + timedelta(days=1), "expense", 18500_00, ("Rent", "expense"), "Apartment Monthly Rent", "bank_transfer", "Prestige Residency", "", None),
        (month_start + timedelta(days=2), "expense", 3890_00, ("Groceries", "expense"), "Weekly Fresh Groceries", "upi", "Zepto & Local Mandi", "", None),
        (month_start + timedelta(days=3), "expense", 1499_00, ("Subscriptions", "expense"), "Cloud & Music Annual/Monthly", "credit_card", "Google One & Spotify", "", None),
        (month_start + timedelta(days=4), "expense", 640_00, ("Food", "expense"), "South Indian Breakfast & Filter Coffee", "upi", "MTR", "", None),
        (month_start + timedelta(days=5), "expense", 2350_00, ("Electricity", "expense"), "Monthly Power Bill", "upi", "BESCOM", "", None),
        (month_start + timedelta(days=6), "expense", 1800_00, ("Personal care", "expense"), "Haircut & Grooming", "cash", "Naturals Salon", "", None),
        # Delhi Trip assigned transactions
        (delhi_trip.start_date, "expense", 11400_00, ("Transportation", "expense"), "Round-trip Flight BLR-DEL", "credit_card", "IndiGo Airlines", "Booked economy flex", delhi_trip),
        (delhi_trip.start_date, "expense", 8500_00, ("Accommodation", "expense"), "3 Nights Boutique Hotel Stay", "credit_card", "Bloomrooms New Delhi", "Includes breakfast", delhi_trip),
        (delhi_trip.start_date + timedelta(days=1), "expense", 2450_00, ("Food", "expense"), "Old Delhi Street Food & Dinner", "upi", "Karim's & Chandni Chowk", "", delhi_trip),
        (delhi_trip.start_date + timedelta(days=2), "expense", 2600_00, ("Tickets", "expense"), "Taj Mahal & Red Fort Entry", "upi", "ASI Monuments", "", delhi_trip),
        (delhi_trip.start_date + timedelta(days=3), "expense", 1950_00, ("Local transport", "expense"), "Metro Cards & Auto Rickshaws", "cash", "DMRC / Local", "", delhi_trip),
        (delhi_trip.start_date + timedelta(days=3), "expense", 3100_00, ("Shopping", "expense"), "Handicrafts & Souvenirs", "debit_card", "Dilli Haat", "", delhi_trip),
        # Coorg Trip assigned transactions
        (coorg_trip.start_date, "expense", 3400_00, ("Transportation", "expense"), "Highway Fuel & Toll FASTag", "upi", "IndianOil & NHAI", "", coorg_trip),
        (coorg_trip.start_date, "expense", 6200_00, ("Accommodation", "expense"), "Coffee Estate Homestay", "bank_transfer", "Coorg Mist Stay", "", coorg_trip),
        (coorg_trip.start_date + timedelta(days=1), "expense", 1850_00, ("Food", "expense"), "Coorgi Pandi Curry & Estate Coffee", "upi", "Raintree Restaurant", "", coorg_trip),
        (coorg_trip.start_date + timedelta(days=1), "expense", 1400_00, ("Activities", "expense"), "Dubare Elephant Camp & Jeep Safari", "cash", "Forest Dept", "", coorg_trip),
        # Birthday Celebration assigned transactions
        (birthday_event.start_date, "expense", 5400_00, ("Food", "expense"), "Family Celebration Dinner", "credit_card", "Dakshin Pavilion", "", birthday_event),
        (birthday_event.start_date, "expense", 1650_00, ("Food", "expense"), "Custom Truffle Birthday Cake", "upi", "Glen's Bakehouse", "", birthday_event),
        (birthday_event.start_date + timedelta(days=1), "expense", 3200_00, ("Shopping", "expense"), "Gifts & Decorations", "debit_card", "Lifestyle & Local Store", "", birthday_event),
    ]

    for idx, (tx_d, tx_t, amt, cat_key, desc, pm_code, merch, notes, tracker) in enumerate(sample_records, start=1):
        # Clamp date so it never exceeds today + 1
        safe_date = min(tx_d, ref)
        cat = cats.get(cat_key) or cats[("Other", tx_t)]
        pm = pms.get(pm_code) or pms["other"]
        db.session.add(
            Transaction(
                transaction_code=_tx_code(idx, safe_date),
                user_id=user.id,
                tx_date=safe_date,
                tx_type=tx_t,
                amount_paise=amt,
                category_id=cat.id,
                subcategory="",
                description=desc,
                payment_method_id=pm.id,
                merchant=merch,
                notes=notes,
                tracker_id=tracker.id if tracker else None,
                is_demo=True,
            )
        )

    # 3. Create sample budgets
    food_cat = cats.get(("Food", "expense"))
    groceries_cat = cats.get(("Groceries", "expense"))
    budgets = [
        Budget(
            user_id=user.id,
            name="Monthly Overall Spending Limit",
            scope="monthly",
            amount_paise=65000_00,
            period_year=ref.year,
            period_month=ref.month,
            is_demo=True,
        ),
        Budget(
            user_id=user.id,
            name="Food & Dining Budget",
            scope="category",
            category_id=food_cat.id if food_cat else None,
            amount_paise=12000_00,
            period_year=ref.year,
            period_month=ref.month,
            is_demo=True,
        ),
        Budget(
            user_id=user.id,
            name="Groceries Budget",
            scope="category",
            category_id=groceries_cat.id if groceries_cat else None,
            amount_paise=6000_00,
            period_year=ref.year,
            period_month=ref.month,
            is_demo=True,
        ),
        Budget(
            user_id=user.id,
            name="Coorg Trip Budget",
            scope="tracker",
            tracker_id=coorg_trip.id,
            amount_paise=18000_00,
            is_demo=True,
        ),
    ]
    db.session.add_all(budgets)
    db.session.commit()

    return {
        "trackers": 3,
        "transactions": len(sample_records),
        "budgets": len(budgets),
        "already_present": 0,
    }


def clear_demo_data(user: User) -> dict[str, int]:
    """Delete ONLY demo records (is_demo=True), preserving all real financial data."""
    tx_deleted = Transaction.query.filter_by(user_id=user.id, is_demo=True).delete()
    budgets_deleted = Budget.query.filter_by(user_id=user.id, is_demo=True).delete()
    trackers_deleted = Tracker.query.filter_by(user_id=user.id, is_demo=True).delete()
    db.session.commit()
    return {
        "transactions_deleted": tx_deleted,
        "budgets_deleted": budgets_deleted,
        "trackers_deleted": trackers_deleted,
    }
