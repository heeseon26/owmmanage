from __future__ import annotations

import csv
import io
import os
import re
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    delete,
    func,
    select,
    text,
    update,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker


BASE_DIR = Path(__file__).resolve().parent
SEED_DIR = BASE_DIR / "seed_data"
LOCAL_DB_PATH = BASE_DIR / "data" / "orders.db"


class Base(DeclarativeBase):
    pass


class OrderSource(Base):
    __tablename__ = "order_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_or_brand: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    order_channel: Mapped[str] = mapped_column(String(120), nullable=False, default="미등록", index=True)
    url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False, unique=True, index=True)
    chat_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    transaction_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    products: Mapped[list["DirectProduct"]] = relationship(back_populates="vendor")
    orders: Mapped[list["DirectOrder"]] = relationship(back_populates="vendor")


class DirectProduct(Base):
    __tablename__ = "direct_products"
    __table_args__ = (UniqueConstraint("vendor_id", "name", name="uq_direct_product_vendor_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    default_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    vendor: Mapped[Vendor] = relationship(back_populates="products")


class DirectOrder(Base):
    __tablename__ = "direct_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, index=True)
    transaction_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), nullable=False, index=True)
    vendor_name_snapshot: Mapped[str] = mapped_column(String(180), nullable=False)
    chat_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    ordered_by: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    lifecycle_status: Mapped[str] = mapped_column(String(30), nullable=False, default="진행", index=True)
    source_excel_rows: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    vendor: Mapped[Vendor] = relationship(back_populates="orders")
    items: Mapped[list["DirectOrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class DirectOrderItem(Base):
    __tablename__ = "direct_order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("direct_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("direct_products.id"), nullable=True, index=True)
    product_name_snapshot: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    unit_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ordered_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    source_excel_row: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)

    order: Mapped[DirectOrder] = relationship(back_populates="items")
    receipts: Mapped[list["Receipt"]] = relationship(back_populates="order_item", cascade="all, delete-orphan")


class Receipt(Base):
    __tablename__ = "receipts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_item_id: Mapped[int] = mapped_column(ForeignKey("direct_order_items.id", ondelete="CASCADE"), nullable=False, index=True)
    received_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    received_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    supplier: Mapped[str] = mapped_column(String(180), nullable=False, default="")
    checked_by: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)

    order_item: Mapped[DirectOrderItem] = relationship(back_populates="receipts")


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, index=True)


def normalize_database_url(database_url: str | None) -> str:
    if database_url:
        url = database_url.strip()
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        return url
    LOCAL_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{LOCAL_DB_PATH.as_posix()}"


def build_engine(database_url: str | None = None) -> Engine:
    url = normalize_database_url(database_url)
    kwargs: dict[str, Any] = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


def initialize_database(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    seed_database(engine)


@contextmanager
def session_scope(engine: Engine):
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _read_seed_csv(filename: str) -> list[dict[str, str]]:
    path = SEED_DIR / filename
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _to_bool(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "y", "yes"}


def _to_int(value: Any) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    return int(float(str(value).replace(",", "")))


def _to_date(value: Any) -> date | None:
    if value is None or str(value).strip() == "":
        return None
    return date.fromisoformat(str(value).strip())


def seed_database(engine: Engine) -> None:
    """Seed only empty tables. The source spreadsheets are converted to safe CSVs in seed_data/."""
    with session_scope(engine) as session:
        if session.scalar(select(func.count()).select_from(OrderSource)) == 0:
            session.add_all(
                [
                    OrderSource(
                        product_or_brand=row["product_or_brand"],
                        order_channel=row["order_channel"] or "미등록",
                        url=row["url"],
                        notes=row["notes"],
                        active=_to_bool(row["active"]),
                    )
                    for row in _read_seed_csv("order_sources.csv")
                ]
            )

        if session.scalar(select(func.count()).select_from(Vendor)) == 0:
            session.add_all(
                [
                    Vendor(
                        name=row["name"],
                        chat_name=row["chat_name"],
                        transaction_note=row["transaction_note"],
                        active=_to_bool(row["active"]),
                    )
                    for row in _read_seed_csv("vendors.csv")
                ]
            )
            session.flush()

        vendors_by_name = {v.name: v for v in session.scalars(select(Vendor)).all()}

        if session.scalar(select(func.count()).select_from(DirectProduct)) == 0:
            product_rows = _read_seed_csv("direct_products.csv")
            for row in product_rows:
                vendor = vendors_by_name.get(row["vendor_name"])
                if not vendor:
                    vendor = Vendor(name=row["vendor_name"], chat_name="", transaction_note="", active=True)
                    session.add(vendor)
                    session.flush()
                    vendors_by_name[vendor.name] = vendor
                session.add(
                    DirectProduct(
                        vendor_id=vendor.id,
                        name=row["product_name"],
                        default_price=_to_int(row["default_price"]),
                        active=_to_bool(row["active"]),
                        source=row["source"],
                    )
                )
            session.flush()

        products_by_key = {
            (p.vendor_id, p.name): p for p in session.scalars(select(DirectProduct)).all()
        }

        if session.scalar(select(func.count()).select_from(DirectOrder)) == 0:
            order_by_code: dict[str, DirectOrder] = {}
            for row in _read_seed_csv("orders.csv"):
                vendor = vendors_by_name.get(row["vendor_name"])
                if not vendor:
                    vendor = Vendor(
                        name=row["vendor_name"],
                        chat_name=row["chat_name"],
                        transaction_note="",
                        active=True,
                    )
                    session.add(vendor)
                    session.flush()
                    vendors_by_name[vendor.name] = vendor
                order = DirectOrder(
                    order_code=row["order_code"],
                    transaction_date=_to_date(row["transaction_date"]),
                    vendor_id=vendor.id,
                    vendor_name_snapshot=row["vendor_name"],
                    chat_name_snapshot=row["chat_name"],
                    ordered_by=row["ordered_by"],
                    notes=row["notes"],
                    lifecycle_status=row["lifecycle_status"] or "진행",
                    source_excel_rows=row["source_excel_rows"],
                )
                session.add(order)
                order_by_code[order.order_code] = order
            session.flush()

            item_by_code: dict[str, DirectOrderItem] = {}
            for row in _read_seed_csv("order_items.csv"):
                order = order_by_code[row["order_code"]]
                vendor = vendors_by_name.get(row["vendor_name"])
                product = products_by_key.get((vendor.id, row["product_name"])) if vendor else None
                item = DirectOrderItem(
                    order_id=order.id,
                    product_id=product.id if product else None,
                    product_name_snapshot=row["product_name"],
                    unit_price=_to_int(row["unit_price"]),
                    ordered_qty=_to_int(row["ordered_qty"]) or 0,
                    source_excel_row=row["source_excel_row"],
                )
                session.add(item)
                item_by_code[row["item_code"]] = item
            session.flush()

            for row in _read_seed_csv("receipts.csv"):
                received_date = _to_date(row["received_date"])
                if not received_date:
                    continue
                session.add(
                    Receipt(
                        order_item_id=item_by_code[row["item_code"]].id,
                        received_qty=_to_int(row["received_qty"]) or 0,
                        received_date=received_date,
                        supplier=row["supplier"],
                        checked_by=row["checked_by"],
                        note=row["note"],
                    )
                )

            session.add(
                ActivityLog(
                    actor="시스템",
                    action="초기 데이터 가져오기",
                    detail="주문관리.xlsx와 주문사이트 통합 엑셀의 직거래/주문처 데이터를 최초 등록",
                )
            )


def _read_df(engine: Engine, sql: str, params: dict[str, Any] | None = None) -> pd.DataFrame:
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})


def get_order_sources(engine: Engine, search: str = "", channel: str = "전체", include_inactive: bool = False) -> pd.DataFrame:
    conditions = ["1=1"]
    params: dict[str, Any] = {}
    if not include_inactive:
        conditions.append("active = :active")
        params["active"] = True
    if search.strip():
        conditions.append(
            "(LOWER(product_or_brand) LIKE :q OR LOWER(order_channel) LIKE :q OR LOWER(notes) LIKE :q)"
        )
        params["q"] = f"%{search.strip().lower()}%"
    if channel != "전체":
        conditions.append("order_channel = :channel")
        params["channel"] = channel
    return _read_df(
        engine,
        f"""
        SELECT id, product_or_brand, order_channel, url, notes, active
        FROM order_sources
        WHERE {' AND '.join(conditions)}
        ORDER BY product_or_brand
        """,
        params,
    )


def get_order_channels(engine: Engine) -> list[str]:
    df = _read_df(engine, "SELECT DISTINCT order_channel FROM order_sources WHERE active = :active ORDER BY order_channel", {"active": True})
    return [str(x) for x in df["order_channel"].dropna().tolist()]


def get_vendors(engine: Engine, include_inactive: bool = False, search: str = "") -> pd.DataFrame:
    conditions = ["1=1"]
    params: dict[str, Any] = {}
    if not include_inactive:
        conditions.append("v.active = :active")
        params["active"] = True
    if search.strip():
        conditions.append("(LOWER(v.name) LIKE :q OR LOWER(v.chat_name) LIKE :q OR LOWER(v.transaction_note) LIKE :q)")
        params["q"] = f"%{search.strip().lower()}%"
    return _read_df(
        engine,
        f"""
        SELECT v.id, v.name, v.chat_name, v.transaction_note, v.active,
               COUNT(p.id) AS product_count
        FROM vendors v
        LEFT JOIN direct_products p ON p.vendor_id = v.id AND p.active = :product_active
        WHERE {' AND '.join(conditions)}
        GROUP BY v.id, v.name, v.chat_name, v.transaction_note, v.active
        ORDER BY v.name
        """,
        {**params, "product_active": True},
    )


def get_direct_products(engine: Engine, vendor_id: int | None = None, search: str = "", include_inactive: bool = False) -> pd.DataFrame:
    conditions = ["1=1"]
    params: dict[str, Any] = {}
    if vendor_id is not None:
        conditions.append("p.vendor_id = :vendor_id")
        params["vendor_id"] = int(vendor_id)
    if not include_inactive:
        conditions.append("p.active = :active")
        params["active"] = True
    if search.strip():
        conditions.append("(LOWER(p.name) LIKE :q OR LOWER(v.name) LIKE :q OR LOWER(v.chat_name) LIKE :q)")
        params["q"] = f"%{search.strip().lower()}%"
    return _read_df(
        engine,
        f"""
        SELECT p.id, p.vendor_id, v.name AS vendor_name, v.chat_name, p.name AS product_name,
               p.default_price, p.active, p.source
        FROM direct_products p
        JOIN vendors v ON v.id = p.vendor_id
        WHERE {' AND '.join(conditions)}
        ORDER BY v.name, p.name
        """,
        params,
    )


ORDER_LINE_SQL = """
WITH receipt_totals AS (
    SELECT order_item_id,
           COALESCE(SUM(received_qty), 0) AS received_qty,
           MAX(received_date) AS last_received_date
    FROM receipts
    GROUP BY order_item_id
)
SELECT
    o.id AS order_id,
    o.order_code,
    o.transaction_date,
    o.vendor_id,
    o.vendor_name_snapshot AS vendor_name,
    o.chat_name_snapshot AS chat_name,
    o.ordered_by,
    o.notes,
    o.lifecycle_status,
    o.created_at AS order_created_at,
    i.id AS item_id,
    i.product_id,
    i.product_name_snapshot AS product_name,
    i.unit_price,
    i.ordered_qty,
    COALESCE(rt.received_qty, 0) AS received_qty,
    i.ordered_qty - COALESCE(rt.received_qty, 0) AS remaining_qty,
    rt.last_received_date,
    CASE
        WHEN o.lifecycle_status = '취소' THEN '취소'
        WHEN COALESCE(rt.received_qty, 0) = 0 THEN '미입고'
        WHEN COALESCE(rt.received_qty, 0) < i.ordered_qty THEN '부분입고'
        WHEN COALESCE(rt.received_qty, 0) = i.ordered_qty THEN '완료'
        ELSE '초과입고'
    END AS item_status
FROM direct_orders o
JOIN direct_order_items i ON i.order_id = o.id
LEFT JOIN receipt_totals rt ON rt.order_item_id = i.id
"""


def get_order_lines(engine: Engine, search: str = "", include_cancelled: bool = False) -> pd.DataFrame:
    conditions = ["1=1"]
    params: dict[str, Any] = {}
    if not include_cancelled:
        conditions.append("o.lifecycle_status <> '취소'")
    status_query = search.strip() if search.strip() in {"미입고", "부분입고", "완료", "초과입고", "취소"} else ""
    if search.strip() and not status_query:
        conditions.append(
            "(LOWER(o.order_code) LIKE :q OR LOWER(o.vendor_name_snapshot) LIKE :q "
            "OR LOWER(o.chat_name_snapshot) LIKE :q OR LOWER(i.product_name_snapshot) LIKE :q "
            "OR LOWER(o.ordered_by) LIKE :q OR LOWER(o.notes) LIKE :q "
            "OR LOWER(CAST(o.transaction_date AS TEXT)) LIKE :q "
            "OR EXISTS (SELECT 1 FROM receipts rs WHERE rs.order_item_id = i.id AND "
            "(LOWER(rs.supplier) LIKE :q OR LOWER(rs.checked_by) LIKE :q OR LOWER(rs.note) LIKE :q "
            "OR LOWER(CAST(rs.received_date AS TEXT)) LIKE :q)))"
        )
        params["q"] = f"%{search.strip().lower()}%"
    sql = ORDER_LINE_SQL + f" WHERE {' AND '.join(conditions)} ORDER BY o.transaction_date, o.id, i.id"
    df = _read_df(engine, sql, params)
    if not df.empty:
        df["transaction_date"] = pd.to_datetime(df["transaction_date"], errors="coerce").dt.date
        df["last_received_date"] = pd.to_datetime(df["last_received_date"], errors="coerce").dt.date
        if status_query:
            df = df[df["item_status"] == status_query].copy()
    return df


def summarize_orders(lines: pd.DataFrame) -> pd.DataFrame:
    if lines.empty:
        return pd.DataFrame(
            columns=[
                "order_id", "order_code", "transaction_date", "vendor_name", "chat_name", "ordered_by",
                "notes", "lifecycle_status", "item_count", "ordered_qty", "received_qty", "remaining_qty",
                "total_amount", "order_status", "last_received_date",
            ]
        )

    def order_status(group: pd.DataFrame) -> str:
        if (group["item_status"] == "취소").all():
            return "취소"
        if (group["item_status"] == "초과입고").any():
            return "초과입고"
        if (group["item_status"] == "완료").all():
            return "완료"
        if (group["received_qty"] > 0).any():
            return "부분입고"
        return "미입고"

    df = lines.copy()
    df["line_amount"] = df["unit_price"].fillna(0) * df["ordered_qty"].fillna(0)
    records: list[dict[str, Any]] = []
    for order_id, group in df.groupby("order_id", sort=False):
        first = group.iloc[0]
        records.append(
            {
                "order_id": int(order_id),
                "order_code": first["order_code"],
                "transaction_date": first["transaction_date"],
                "vendor_name": first["vendor_name"],
                "chat_name": first["chat_name"],
                "ordered_by": first["ordered_by"],
                "notes": first["notes"],
                "lifecycle_status": first["lifecycle_status"],
                "item_count": int(len(group)),
                "ordered_qty": int(group["ordered_qty"].sum()),
                "received_qty": int(group["received_qty"].sum()),
                "remaining_qty": int(group["remaining_qty"].sum()),
                "total_amount": int(group["line_amount"].sum()),
                "order_status": order_status(group),
                "last_received_date": group["last_received_date"].dropna().max() if group["last_received_date"].notna().any() else None,
            }
        )
    out = pd.DataFrame(records)
    out["sort_date"] = pd.to_datetime(out["transaction_date"], errors="coerce")
    out = out.sort_values(["sort_date", "order_id"], na_position="last").drop(columns=["sort_date"])
    return out


def get_receipts_for_order(engine: Engine, order_id: int) -> pd.DataFrame:
    return _read_df(
        engine,
        """
        SELECT r.id, r.received_date, i.product_name_snapshot AS product_name,
               r.received_qty, r.supplier, r.checked_by, r.note, r.created_at
        FROM receipts r
        JOIN direct_order_items i ON i.id = r.order_item_id
        WHERE i.order_id = :order_id
        ORDER BY r.received_date, r.id
        """,
        {"order_id": int(order_id)},
    )


def get_recent_receipts(engine: Engine, limit: int = 10) -> pd.DataFrame:
    return _read_df(
        engine,
        """
        SELECT r.received_date, o.order_code, o.vendor_name_snapshot AS vendor_name,
               i.product_name_snapshot AS product_name, r.received_qty, r.checked_by
        FROM receipts r
        JOIN direct_order_items i ON i.id = r.order_item_id
        JOIN direct_orders o ON o.id = i.order_id
        ORDER BY r.received_date DESC, r.id DESC
        LIMIT :limit
        """,
        {"limit": int(limit)},
    )


def get_global_search(engine: Engine, query: str) -> dict[str, pd.DataFrame]:
    return {
        "order_sources": get_order_sources(engine, search=query, include_inactive=True),
        "direct_products": get_direct_products(engine, search=query, include_inactive=True),
        "orders": summarize_orders(get_order_lines(engine, search=query, include_cancelled=True)),
    }


def generate_order_code(session: Session, transaction_date: date | None) -> str:
    prefix = (transaction_date or date.today()).strftime("DJ-%Y%m%d")
    existing = session.scalars(select(DirectOrder.order_code).where(DirectOrder.order_code.like(f"{prefix}-%"))).all()
    numbers = []
    for code in existing:
        match = re.search(r"-(\d+)$", code)
        if match:
            numbers.append(int(match.group(1)))
    return f"{prefix}-{(max(numbers, default=0) + 1):03d}"


def create_direct_order(
    engine: Engine,
    *,
    transaction_date: date | None,
    vendor_id: int,
    chat_name: str,
    ordered_by: str,
    notes: str,
    items: Iterable[dict[str, Any]],
    actor: str,
) -> str:
    cleaned_items = [item for item in items if str(item.get("product_name", "")).strip() and int(item.get("ordered_qty", 0)) > 0]
    if not cleaned_items:
        raise ValueError("주문 제품을 한 개 이상 입력해주세요.")

    with session_scope(engine) as session:
        vendor = session.get(Vendor, int(vendor_id))
        if not vendor:
            raise ValueError("선택한 업체를 찾을 수 없습니다.")
        order_code = generate_order_code(session, transaction_date)
        order = DirectOrder(
            order_code=order_code,
            transaction_date=transaction_date,
            vendor_id=vendor.id,
            vendor_name_snapshot=vendor.name,
            chat_name_snapshot=chat_name.strip(),
            ordered_by=ordered_by.strip(),
            notes=notes.strip(),
            lifecycle_status="진행",
        )
        session.add(order)
        session.flush()

        for item in cleaned_items:
            product_name = str(item["product_name"]).strip()
            product_id = item.get("product_id")
            product = session.get(DirectProduct, int(product_id)) if product_id else None
            if not product and item.get("save_as_product"):
                product = session.scalar(
                    select(DirectProduct).where(
                        DirectProduct.vendor_id == vendor.id,
                        DirectProduct.name == product_name,
                    )
                )
                if not product:
                    product = DirectProduct(
                        vendor_id=vendor.id,
                        name=product_name,
                        default_price=_to_int(item.get("unit_price")),
                        active=True,
                        source="앱에서 신규 주문 등록",
                    )
                    session.add(product)
                    session.flush()
            session.add(
                DirectOrderItem(
                    order_id=order.id,
                    product_id=product.id if product else None,
                    product_name_snapshot=product_name,
                    unit_price=_to_int(item.get("unit_price")),
                    ordered_qty=int(item["ordered_qty"]),
                )
            )
        session.add(ActivityLog(actor=actor or ordered_by, action="직거래 주문 추가", detail=f"{order_code} / {vendor.name} / {len(cleaned_items)}개 품목"))
        return order_code


def add_receipts(
    engine: Engine,
    *,
    quantities: dict[int, int],
    received_date: date,
    supplier: str,
    checked_by: str,
    note: str,
    actor: str,
) -> int:
    entries = [(int(item_id), int(qty)) for item_id, qty in quantities.items() if int(qty) != 0]
    if not entries:
        raise ValueError("입고 수량을 한 개 이상 입력해주세요.")
    if not checked_by.strip():
        raise ValueError("입고를 확인한 직원 이름을 입력해주세요.")
    with session_scope(engine) as session:
        count = 0
        order_codes: set[str] = set()
        for item_id, qty in entries:
            item = session.get(DirectOrderItem, item_id)
            if not item:
                continue
            order_codes.add(item.order.order_code)
            session.add(
                Receipt(
                    order_item_id=item_id,
                    received_qty=qty,
                    received_date=received_date,
                    supplier=supplier.strip(),
                    checked_by=checked_by.strip(),
                    note=note.strip(),
                )
            )
            count += 1
        session.add(
            ActivityLog(
                actor=actor or checked_by,
                action="입고 수량 등록",
                detail=f"{', '.join(sorted(order_codes))} / {count}개 품목",
            )
        )
        return count


def cancel_order(engine: Engine, order_id: int, actor: str, reason: str) -> None:
    with session_scope(engine) as session:
        order = session.get(DirectOrder, int(order_id))
        if not order:
            raise ValueError("주문을 찾을 수 없습니다.")
        order.lifecycle_status = "취소"
        order.notes = (order.notes + "\n" if order.notes else "") + f"[취소 사유] {reason.strip()}"
        session.add(ActivityLog(actor=actor, action="주문 취소", detail=f"{order.order_code} / {reason.strip()}"))


def upsert_vendor(engine: Engine, vendor_id: int | None, name: str, chat_name: str, transaction_note: str, active: bool, actor: str) -> int:
    if not name.strip():
        raise ValueError("업체명을 입력해주세요.")
    with session_scope(engine) as session:
        if vendor_id:
            vendor = session.get(Vendor, int(vendor_id))
            if not vendor:
                raise ValueError("업체를 찾을 수 없습니다.")
            action = "직거래 업체 수정"
        else:
            vendor = Vendor(name=name.strip())
            session.add(vendor)
            action = "직거래 업체 추가"
        vendor.name = name.strip()
        vendor.chat_name = chat_name.strip()
        vendor.transaction_note = transaction_note.strip()
        vendor.active = bool(active)
        session.flush()
        session.add(ActivityLog(actor=actor, action=action, detail=vendor.name))
        return vendor.id


def upsert_product(engine: Engine, product_id: int | None, vendor_id: int, name: str, default_price: int | None, active: bool, actor: str) -> int:
    if not name.strip():
        raise ValueError("제품명을 입력해주세요.")
    with session_scope(engine) as session:
        if product_id:
            product = session.get(DirectProduct, int(product_id))
            if not product:
                raise ValueError("제품을 찾을 수 없습니다.")
            action = "직거래 제품 수정"
        else:
            product = DirectProduct(vendor_id=int(vendor_id), name=name.strip(), source="앱에서 추가")
            session.add(product)
            action = "직거래 제품 추가"
        product.vendor_id = int(vendor_id)
        product.name = name.strip()
        product.default_price = _to_int(default_price)
        product.active = bool(active)
        session.flush()
        session.add(ActivityLog(actor=actor, action=action, detail=product.name))
        return product.id


def upsert_order_source(engine: Engine, source_id: int | None, product_or_brand: str, order_channel: str, url: str, notes: str, active: bool, actor: str) -> int:
    if not product_or_brand.strip():
        raise ValueError("브랜드 또는 제품명을 입력해주세요.")
    with session_scope(engine) as session:
        if source_id:
            source = session.get(OrderSource, int(source_id))
            if not source:
                raise ValueError("주문처 항목을 찾을 수 없습니다.")
            action = "일반 주문처 수정"
        else:
            source = OrderSource(product_or_brand=product_or_brand.strip())
            session.add(source)
            action = "일반 주문처 추가"
        source.product_or_brand = product_or_brand.strip()
        source.order_channel = order_channel.strip() or "미등록"
        source.url = url.strip()
        source.notes = notes.strip()
        source.active = bool(active)
        session.flush()
        session.add(ActivityLog(actor=actor, action=action, detail=source.product_or_brand))
        return source.id


def get_activity_log(engine: Engine, limit: int = 100) -> pd.DataFrame:
    return _read_df(
        engine,
        "SELECT created_at, actor, action, detail FROM activity_logs ORDER BY created_at DESC LIMIT :limit",
        {"limit": int(limit)},
    )


def export_database_xlsx(engine: Engine) -> bytes:
    tables = {
        "일반주문처": "SELECT * FROM order_sources ORDER BY product_or_brand",
        "직거래업체": "SELECT * FROM vendors ORDER BY name",
        "직거래제품": "SELECT p.*, v.name AS vendor_name FROM direct_products p JOIN vendors v ON v.id=p.vendor_id ORDER BY v.name, p.name",
        "직거래주문": "SELECT * FROM direct_orders ORDER BY transaction_date, id",
        "주문제품": "SELECT * FROM direct_order_items ORDER BY order_id, id",
        "입고기록": "SELECT * FROM receipts ORDER BY received_date, id",
        "활동기록": "SELECT * FROM activity_logs ORDER BY created_at DESC",
    }
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for sheet_name, sql in tables.items():
            _read_df(engine, sql).to_excel(writer, sheet_name=sheet_name, index=False)
    return output.getvalue()


def database_mode(engine: Engine) -> str:
    return "SQLite(로컬/테스트)" if engine.url.get_backend_name() == "sqlite" else "PostgreSQL/Supabase(운영)"
