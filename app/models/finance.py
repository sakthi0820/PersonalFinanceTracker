"""Core financial database models using exact integer-paise representation."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Index, UniqueConstraint

from app.extensions import db


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Category(db.Model):
    """Income and expense categories (supports custom & subcategories)."""

    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint("category_type IN ('income', 'expense')", name="ck_category_type"),
        UniqueConstraint("user_id", "name", "category_type", "parent_id", name="uq_user_cat"),
        Index("ix_categories_user_type", "user_id", "category_type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(80), nullable=False)
    category_type = db.Column(db.String(16), nullable=False, default="expense")
    parent_id = db.Column(
        db.Integer, db.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    color = db.Column(db.String(7), nullable=False, default="#6366f1")
    icon = db.Column(db.String(40), nullable=False, default="tag")
    is_default = db.Column(db.Boolean, nullable=False, default=False)
    is_trip_category = db.Column(db.Boolean, nullable=False, default=False)
    is_archived = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    user = db.relationship("User", back_populates="categories")
    parent = db.relationship("Category", remote_side=[id], backref="subcategories")
    transactions = db.relationship("Transaction", back_populates="category")


class PaymentMethod(db.Model):
    """Normalized payment methods (Cash, UPI, Bank transfer, Debit/Credit card, Other)."""

    __tablename__ = "payment_methods"
    __table_args__ = (
        UniqueConstraint("user_id", "code", name="uq_user_payment_code"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(64), nullable=False)
    code = db.Column(db.String(32), nullable=False)
    icon = db.Column(db.String(40), nullable=False, default="wallet")
    is_default = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    user = db.relationship("User", back_populates="payment_methods")
    transactions = db.relationship("Transaction", back_populates="payment_method")


class Tracker(db.Model):
    """Independent expense trackers (Trips, Events, Shopping, Projects, Custom)."""

    __tablename__ = "trackers"
    __table_args__ = (
        CheckConstraint("planned_budget_paise >= 0", name="ck_tracker_budget_nonneg"),
        CheckConstraint(
            "tracker_type IN ('trip', 'event', 'shopping', 'project', 'monthly', 'custom')",
            name="ck_tracker_type",
        ),
        CheckConstraint(
            "status IN ('active', 'completed', 'archived')",
            name="ck_tracker_status",
        ),
        Index("ix_trackers_user_status", "user_id", "status", "tracker_type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(120), nullable=False)
    tracker_type = db.Column(db.String(32), nullable=False, default="custom")
    description = db.Column(db.Text, nullable=False, default="")
    destination = db.Column(db.String(160), nullable=True)
    start_date = db.Column(db.Date, nullable=True)
    end_date = db.Column(db.Date, nullable=True)
    planned_budget_paise = db.Column(db.BigInteger, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default="active")
    color = db.Column(db.String(7), nullable=False, default="#6366f1")
    icon = db.Column(db.String(40), nullable=False, default="layers")
    notes = db.Column(db.Text, nullable=False, default="")
    is_demo = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    user = db.relationship("User", back_populates="trackers")
    transactions = db.relationship("Transaction", back_populates="tracker")
    budgets = db.relationship("Budget", back_populates="tracker")


class Transaction(db.Model):
    """Single source of truth for all income & expense records (stored in integer paise)."""

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("tx_type IN ('income', 'expense')", name="ck_tx_type"),
        CheckConstraint("amount_paise > 0", name="ck_tx_amount_pos"),
        Index("ix_tx_user_date_type", "user_id", "tx_date", "tx_type"),
        Index("ix_tx_user_tracker_date", "user_id", "tracker_id", "tx_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    transaction_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tx_date = db.Column(db.Date, nullable=False, index=True)
    tx_type = db.Column(db.String(16), nullable=False)
    amount_paise = db.Column(db.BigInteger, nullable=False)
    category_id = db.Column(
        db.Integer, db.ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    subcategory = db.Column(db.String(80), nullable=False, default="")
    description = db.Column(db.String(255), nullable=False)
    payment_method_id = db.Column(
        db.Integer,
        db.ForeignKey("payment_methods.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    merchant = db.Column(db.String(120), nullable=False, default="")
    notes = db.Column(db.Text, nullable=False, default="")
    tracker_id = db.Column(
        db.Integer, db.ForeignKey("trackers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    is_demo = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    user = db.relationship("User", back_populates="transactions")
    category = db.relationship("Category", back_populates="transactions")
    payment_method = db.relationship("PaymentMethod", back_populates="transactions")
    tracker = db.relationship("Tracker", back_populates="transactions")
    attachments = db.relationship(
        "Attachment",
        back_populates="transaction",
        cascade="all, delete-orphan",
        order_by="Attachment.created_at.desc()",
    )


class Attachment(db.Model):
    """Receipt attachments (PDF or Image) linked to transactions."""

    __tablename__ = "attachments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    transaction_id = db.Column(
        db.Integer, db.ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False, unique=True)
    mime_type = db.Column(db.String(100), nullable=False)
    file_size_bytes = db.Column(db.Integer, nullable=False)
    file_ext = db.Column(db.String(16), nullable=False)
    sha256_hash = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    transaction = db.relationship("Transaction", back_populates="attachments")


class Budget(db.Model):
    """Budgets (Monthly overall, Category-wise, Tracker-wise, Custom period)."""

    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_budget_amount_pos"),
        CheckConstraint(
            "scope IN ('monthly', 'category', 'tracker', 'custom')",
            name="ck_budget_scope",
        ),
        Index("ix_budgets_user_scope", "user_id", "scope", "is_active"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(120), nullable=False)
    scope = db.Column(db.String(24), nullable=False, default="monthly")
    amount_paise = db.Column(db.BigInteger, nullable=False)
    category_id = db.Column(
        db.Integer, db.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    tracker_id = db.Column(
        db.Integer, db.ForeignKey("trackers.id", ondelete="SET NULL"), nullable=True
    )
    period_year = db.Column(db.Integer, nullable=True)
    period_month = db.Column(db.Integer, nullable=True)
    start_date = db.Column(db.Date, nullable=True)
    end_date = db.Column(db.Date, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    is_demo = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    user = db.relationship("User", back_populates="budgets")
    category = db.relationship("Category")
    tracker = db.relationship("Tracker", back_populates="budgets")
