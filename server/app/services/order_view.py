"""발주 초안·발주 응답에 품목명·단위·거래처·단가·금액을 붙인다 (#54).

응답을 만들 때 products / suppliers 를 한 번에 조회해서 합친다.
발주의 거래처만은 발주할 때 orders 에 저장한 값을 쓴다 (#80).

금액 계산
- products.unit_price 는 "묶음 1개 가격", pack_size 는 "묶음 1개에 든 기본 단위 수량" (#30)
- 금액 = 수량 ÷ pack_size × unit_price (pack_size 가 없으면 기본 단위 1개 가격으로 봄)
- 단가가 없는 품목은 금액 null
- 합계 금액 = 금액이 있는 품목들의 합 (금액 있는 품목이 하나도 없으면 null)

입고 예정일 (#114, 응답에서 계산)
- 품목 = 발주일(한국 시간 날짜) + 발주 시점 리드타임(order_items.lead_time, 일, #121)
  - #121 이전 발주(저장값 없음)는 품목의 현재 리드타임(products.lead_time). 리드타임 없으면 null
- 발주 = 품목 입고 예정일 중 가장 늦은 날 (리드타임 있는 품목이 하나도 없으면 null)
"""
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem
from app.models.order_draft import OrderDraft, OrderDraftItem
from app.models.product import Product
from app.models.supplier import Supplier

# dashboard_service 가 이 모듈을 import 하므로 KST 는 여기서 따로 정의 (순환 import 방지)
KST = timezone(timedelta(hours=9))


def load_products(db: Session, store_id: int, product_ids: Iterable[int]) -> dict[int, dict]:
    """{product_id: {product_name, unit, supplier_id, supplier_name, unit_price, pack_size}}"""
    ids = set(product_ids)
    if not ids:
        return {}

    products = db.query(Product).filter(Product.store_id == store_id, Product.id.in_(ids)).all()
    supplier_ids = {p.supplier_id for p in products if p.supplier_id is not None}
    supplier_names = (
        {
            sid: name
            for sid, name in db.query(Supplier.id, Supplier.name)
            .filter(Supplier.store_id == store_id, Supplier.id.in_(supplier_ids))
            .all()
        }
        if supplier_ids
        else {}
    )

    return {
        p.id: {
            "product_name": p.name,
            "unit": p.unit,
            "supplier_id": p.supplier_id,
            "supplier_name": supplier_names.get(p.supplier_id),
            "unit_price": p.unit_price,
            "pack_size": p.pack_size,
            "lead_time": p.lead_time,
        }
        for p in products
    }


def line_amount(quantity: Decimal | int | None, unit_price: int | None, pack_size: Decimal | None) -> int | None:
    """수량 × 단가 (묶음 기준). 단가가 없으면 None."""
    if unit_price is None or quantity is None:
        return None
    packs = Decimal(quantity) / Decimal(pack_size) if pack_size else Decimal(quantity)
    return int((packs * unit_price).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _product_fields(product_id: int, quantity, products: dict[int, dict]) -> dict:
    info = products.get(product_id, {})
    return {
        "product_name": info.get("product_name"),
        "unit": info.get("unit"),
        "supplier_id": info.get("supplier_id"),
        "supplier_name": info.get("supplier_name"),
        "unit_price": info.get("unit_price"),
        "pack_size": info.get("pack_size"),
        "amount": line_amount(quantity, info.get("unit_price"), info.get("pack_size")),
    }


def order_date_kst(created_at: datetime | None) -> date | None:
    """발주 시각 → 한국 시간 날짜. tz 정보가 없으면 UTC 로 본다 (SQLite 는 tz 없이 돌려줌)."""
    if created_at is None:
        return None
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return created_at.astimezone(KST).date()


def arrival_date(ordered_on: date | None, lead_time: int | None) -> date | None:
    """입고 예정일 = 발주일 + 리드타임(일). 둘 중 하나라도 없으면 None (리드타임 0 은 당일)."""
    if ordered_on is None or lead_time is None:
        return None
    return ordered_on + timedelta(days=lead_time)


def _order_item_lead_time(item: OrderItem, products: dict[int, dict]) -> int | None:
    """발주 품목의 리드타임: 발주 시점에 저장한 값 (#121), 없으면(#121 이전 발주) 품목의 현재 값."""
    if item.lead_time is not None:
        return item.lead_time
    return products.get(item.product_id, {}).get("lead_time")


def _total(amounts: list[int | None]) -> int | None:
    known = [a for a in amounts if a is not None]
    return sum(known) if known else None


def draft_item_view(item: OrderDraftItem, products: dict[int, dict]) -> dict:
    # 최종 수량 = 사장님 수정값, 없으면 AI 추천값
    quantity = item.adjusted_quantity if item.adjusted_quantity is not None else item.suggested_quantity
    return {
        "id": item.id,
        "draft_id": item.draft_id,
        "product_id": item.product_id,
        "suggested_quantity": item.suggested_quantity,
        "adjusted_quantity": item.adjusted_quantity,
        "adjusted_base_quantity": item.adjusted_base_quantity,
        "previous_adjusted_quantity": item.previous_adjusted_quantity,
        "adjustment_reset": item.previous_adjusted_quantity is not None,
        "quantity": quantity,
        "forecast_qty": item.forecast_qty,
        "current_stock": item.current_stock,
        "incoming_qty": item.incoming_qty,
        "safety_stock": item.safety_stock,
        "explanation": item.explanation,
        **_product_fields(item.product_id, quantity, products),
    }


def _draft_model(items: list[dict]) -> dict:
    """초안 단위 예측 모델 (#119). 품목 explanation.model 이 모두 같으면 그 값, 섞였거나 없으면 null."""
    models = set()
    for item in items:
        model = (item["explanation"] or {}).get("model")
        if isinstance(model, dict):
            models.add((model.get("name"), model.get("version"), model.get("algorithm")))
    name, version, algorithm = next(iter(models)) if len(models) == 1 else (None, None, None)
    return {"model_name": name, "model_version": version, "algorithm": algorithm}


def draft_view(draft: OrderDraft, products: dict[int, dict]) -> dict:
    items = [draft_item_view(i, products) for i in sorted(draft.items, key=lambda i: i.id)]
    return {
        "id": draft.id,
        "store_id": draft.store_id,
        "status": draft.status,
        "created_at": draft.created_at,
        "item_count": len(items),
        "total_amount": _total([i["amount"] for i in items]),
        **_draft_model(items),
        "items": items,
    }


def order_view(order: Order, products: dict[int, dict]) -> dict:
    # 발주의 거래처 = 발주할 때 저장한 값 (#80). 품목의 지금 거래처가 바뀌어도 그대로 보여준다.
    # 저장된 거래처가 있으면 품목 행의 거래처도 같은 값으로 맞춘다 (한 발주 = 한 거래처).
    # 저장값이 없는 발주(#65 이전, 거래처가 섞여 있던 발주)는 품목별로 품목의 지금 거래처를 보여준다.
    has_snapshot = order.supplier_id is not None or order.supplier_name is not None
    ordered_on = order_date_kst(order.created_at)
    items = []
    for i in sorted(order.items, key=lambda i: i.id):
        row = {
            "id": i.id,
            "order_id": i.order_id,
            "product_id": i.product_id,
            "quantity": i.quantity,
            **_product_fields(i.product_id, i.quantity, products),
            "expected_arrival_date": arrival_date(ordered_on, _order_item_lead_time(i, products)),
        }
        if has_snapshot:
            row["supplier_id"] = order.supplier_id
            row["supplier_name"] = order.supplier_name
        items.append(row)
    return {
        "id": order.id,
        "store_id": order.store_id,
        "draft_id": order.draft_id,
        "status": order.status,
        "created_at": order.created_at,
        "supplier_id": order.supplier_id,
        "supplier_name": order.supplier_name,
        "item_count": len(items),
        "total_amount": _total([i["amount"] for i in items]),
        "expected_arrival_date": max(
            (i["expected_arrival_date"] for i in items if i["expected_arrival_date"] is not None), default=None
        ),
        "items": items,
    }


def draft_views(db: Session, store_id: int, drafts: list[OrderDraft]) -> list[dict]:
    products = load_products(db, store_id, (i.product_id for d in drafts for i in d.items))
    return [draft_view(d, products) for d in drafts]


def order_views(db: Session, store_id: int, orders: list[Order]) -> list[dict]:
    products = load_products(db, store_id, (i.product_id for o in orders for i in o.items))
    return [order_view(o, products) for o in orders]


def single_draft_item_view(db: Session, store_id: int, item: OrderDraftItem) -> dict:
    return draft_item_view(item, load_products(db, store_id, [item.product_id]))