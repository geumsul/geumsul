"""발주 초안·발주 응답에 품목명·단위·거래처·단가·금액을 붙인다 (#54).

DB 구조는 바꾸지 않고, 응답을 만들 때 products / suppliers 를 한 번에 조회해서 합친다.

금액 계산
- products.unit_price 는 "묶음 1개 가격", pack_size 는 "묶음 1개에 든 기본 단위 수량" (#30)
- 금액 = 수량 ÷ pack_size × unit_price (pack_size 가 없으면 기본 단위 1개 가격으로 봄)
- 단가가 없는 품목은 금액 null
- 합계 금액 = 금액이 있는 품목들의 합 (금액 있는 품목이 하나도 없으면 null)
"""
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from sqlalchemy.orm import Session

from app.models.order import Order
from app.models.order_draft import OrderDraft, OrderDraftItem
from app.models.product import Product
from app.models.supplier import Supplier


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
        "quantity": quantity,
        "forecast_qty": item.forecast_qty,
        "current_stock": item.current_stock,
        "incoming_qty": item.incoming_qty,
        "safety_stock": item.safety_stock,
        "explanation": item.explanation,
        **_product_fields(item.product_id, quantity, products),
    }


def draft_view(draft: OrderDraft, products: dict[int, dict]) -> dict:
    items = [draft_item_view(i, products) for i in sorted(draft.items, key=lambda i: i.id)]
    return {
        "id": draft.id,
        "store_id": draft.store_id,
        "status": draft.status,
        "created_at": draft.created_at,
        "item_count": len(items),
        "total_amount": _total([i["amount"] for i in items]),
        "items": items,
    }


def order_view(order: Order, products: dict[int, dict]) -> dict:
    items = [
        {
            "id": i.id,
            "order_id": i.order_id,
            "product_id": i.product_id,
            "quantity": i.quantity,
            **_product_fields(i.product_id, i.quantity, products),
        }
        for i in sorted(order.items, key=lambda i: i.id)
    ]
    # 발주의 거래처 = 품목들의 거래처 (#65 부터 승인 시 거래처별로 나누므로 보통 1곳). 섞여 있으면 null
    supplier_ids = {i["supplier_id"] for i in items}
    supplier_id = supplier_ids.pop() if len(supplier_ids) == 1 else None
    supplier_name = next((i["supplier_name"] for i in items if i["supplier_id"] == supplier_id), None) if supplier_id else None
    return {
        "id": order.id,
        "store_id": order.store_id,
        "draft_id": order.draft_id,
        "status": order.status,
        "created_at": order.created_at,
        "supplier_id": supplier_id,
        "supplier_name": supplier_name,
        "item_count": len(items),
        "total_amount": _total([i["amount"] for i in items]),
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