from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DraftItemLogChangeType, ProductUnit
from app.schemas.common import Quantity
from app.schemas.order import OrderResponse

DraftStatus = Literal["PENDING", "APPROVED", "REJECTED", "EXPIRED"]


class ExplanationFactor(BaseModel):
    feature: str                    # 요인 키 (예: "forecast_demand", "menu:아메리카노", "current_stock", "event:GROUP_ORDER")
    label: str                      # 화면에 보여줄 설명 (예: "아메리카노 예측 120잔")
    effect: Optional[float] = None  # 추천 수량에 준 영향 (+ 늘림 / - 줄임, 재료 단위)
    # ---- 매장 일정 요인(event:*)에만 있음 (#141) ----
    event_type: Optional[str] = None   # GROUP_ORDER / EVENT / CLOSED
    event_date: Optional[date] = None  # 일정 날짜
    category: Optional[str] = None     # 메뉴 분류 (휴무는 null)
    menu_qty: Optional[float] = None   # 일정으로 더해지거나(+) 빠진(−) 메뉴 개수


class ExplanationModel(BaseModel):
    """이 품목 계산에 쓴 예측 모델 (#119)."""
    name: str        # model_versions.name (예: menu_demand_lgbm_global)
    version: str     # 예: 2026.12.04
    algorithm: str   # 예: lightgbm


class ColdStartBasis(BaseModel):
    """콜드스타트 메뉴의 대체 수요 기준 (#143).

    method
    - OWN_AVERAGE: 이 메뉴의 최근 판매 평균 (판매가 있는 메뉴)
    - CATEGORY_AVERAGE: 같은 분류 다른 메뉴들의 최근 평균 (판매가 아예 없는 신메뉴)
    """
    menu_id: int
    menu_name: str
    method: str                     # OWN_AVERAGE / CATEGORY_AVERAGE
    category: Optional[str] = None  # 메뉴 분류 (OWN_AVERAGE 는 분류가 없을 수 있음)
    history_days: int    # 이 메뉴의 판매 기록 날짜 수 (14 미만)
    period_from: date    # 평균 기간 시작 (OWN: 이 메뉴 첫 판매일, CATEGORY: 오늘 − 14)
    period_to: date      # 평균 기간 끝 (어제)
    sales_days: int      # 나눈 일수 = 평균 기간 중 매장 판매 기록이 있는 날짜 수
    menu_count: int      # 평균에 쓴 메뉴 수 (OWN 은 1)
    daily_qty: float     # 메뉴 1개 하루 평균 판매량 = 이 메뉴의 하루 예측


class Explanation(BaseModel):
    """예측 근거 (#65, predict_reason 대체)."""
    factors: List[ExplanationFactor] = []
    # 판매 이력이 부족해 대체 방식으로 예측한 메뉴가 섞였으면 true
    # (AI 가 붙인 forecasts.is_cold_start, 또는 #143 분류 평균)
    cold_start: bool = False
    cold_start_basis: List[ColdStartBasis] = []  # 대체 수요(자기 평균·분류 평균)를 쓴 메뉴별 기준 (#143). 없으면 []
    # 쓴 예측 모델 (#119). 예측 없이 안전재고만으로 들어간 품목, 모델이 섞인 품목, #119 이전 초안은 null
    model: Optional[ExplanationModel] = None


class OrderDraftItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    draft_id: int
    product_id: int
    suggested_quantity: Quantity                    # 추천 수량
    adjusted_quantity: Optional[Quantity] = None    # 사장님 수정 수량 (수정 안 했으면 null)

    # ---- 재생성 시 오래된 수정값 처리 (#78) ----
    adjusted_base_quantity: Optional[Quantity] = None      # 사장님이 고칠 때의 추천 수량
    previous_adjusted_quantity: Optional[Quantity] = None  # 재생성으로 초기화된 사장님 수정값 (다시 고치면 null)
    adjustment_reset: bool = False                         # true = 추천이 바뀌어 수정값을 초기화함 → 화면에 알림

    # ---- 계산 근거 (#65) ----
    forecast_qty: Optional[Quantity] = None    # 기간 내 예측 재료 수요
    current_stock: Optional[Quantity] = None   # 현재 재고 (초안 만들 때)
    incoming_qty: Optional[Quantity] = None    # 입고 예정
    safety_stock: Optional[Quantity] = None    # 안전재고 (초안 만들 때)
    explanation: Optional[Explanation] = None  # 예측 근거 (predict_reason 대체)

    # ---- 프론트 표시용 (#54) ----
    quantity: Optional[Quantity] = None        # 최종 수량 (수정값, 없으면 추천값)
    product_name: Optional[str] = None
    unit: Optional[ProductUnit] = None
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    unit_price: Optional[int] = None           # 묶음 1개 가격 (원)
    pack_size: Optional[Quantity] = None       # 묶음 1개에 든 기본 단위 수량
    amount: Optional[int] = None               # 금액 = 최종 수량 ÷ pack_size × unit_price (단가 없으면 null)


class OrderDraftItemUpdate(BaseModel):
    adjusted_quantity: Quantity = Field(ge=0, description="사장님이 수정할 수량 (0 = 이번엔 발주 안 함, 소수 셋째 자리까지)")


class OrderDraftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    status: str            # PENDING(대기) / APPROVED(승인) / REJECTED(반려) / EXPIRED(만료, #79)
    created_at: datetime
    item_count: int = 0                    # 품목 수 (#54)
    total_amount: Optional[int] = None     # 합계 금액 — 금액 있는 품목 합 (하나도 없으면 null) (#54)
    # 이 초안을 만든 예측 모델 (#119). 기본은 설정 DRAFT_MODEL_NAME 모델, 그 예측이 없으면 대체 모델.
    # 품목들이 모두 같은 모델일 때만 값이 있고, 모델이 섞였거나 정보가 없으면(이전 초안·더미) null
    model_name: Optional[str] = None
    model_version: Optional[str] = None
    algorithm: Optional[str] = None
    items: List[OrderDraftItemResponse] = []


class OrderDraftItemLogResponse(BaseModel):
    """수량 수정 이력 1건 (AI 피드백 학습용)."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    draft_id: int
    item_id: Optional[int] = None  # 초안 재생성으로 품목이 빠지면 null (이력은 보존, #65)
    product_id: int
    suggested_quantity: Quantity  # AI 추천 수량
    before_quantity: Quantity     # 수정 전
    after_quantity: Quantity      # 수정 후
    changed_by: Optional[int] = None
    change_type: DraftItemLogChangeType = DraftItemLogChangeType.OWNER_EDIT  # OWNER_EDIT / REGENERATE_RESET (#78)
    created_at: Optional[datetime] = None


class DummyDraftResult(BaseModel):
    message: str
    draft_id: int
    item_id: int


class SkippedMenu(BaseModel):
    menu_id: int
    menu_name: str


class DraftWarning(BaseModel):
    """초안은 만들었지만 사장님 확인이 필요한 것 (#141).

    code
    - EVENT_ON_CLOSED_DAY: 휴무일에 단체 주문·행사가 같이 등록됨 → 휴무(0)로 계산
    - EVENT_NOT_APPLIED: 등록한 일정이 이번 초안에 반영되지 않음 (reason 참고)
    """
    code: str
    reason: Optional[str] = None  # EVENT_NOT_APPLIED 만: NO_MENU / NO_FORECAST / OUT_OF_PERIOD
    message: str                  # 화면에 그대로 보여줄 문장
    event_date: Optional[date] = None  # OUT_OF_PERIOD 는 여러 날짜를 묶어서 null
    event_ids: List[int] = []     # 관련 일정 id


class DraftGenerateResult(BaseModel):
    """POST /order-drafts/generate 응답 (#65)."""
    message: str
    created: bool                              # true = 새 초안 / false = 오늘 대기 중인 초안을 갱신했거나 만들 게 없음
    draft: Optional[OrderDraftResponse] = None  # 부족한 재료가 없고 오늘 초안도 없으면 null
    skipped_menus: List[SkippedMenu] = []       # 예측이 없어 계산에서 빠진 메뉴
    reset_item_ids: List[int] = []              # 추천이 바뀌어 사장님 수정값을 초기화한 품목 id (#78)
    expired_draft_ids: List[int] = []           # 이번에 만료(EXPIRED) 처리한 이전 날짜 대기 초안 id (#79)
    warnings: List[DraftWarning] = []           # 확인이 필요한 일정 등 (#141)


class DraftApproveResponse(OrderDraftResponse):
    """승인 결과 = 초안 + 거래처별로 나눠 생성된 발주들 (#65)."""
    order_id: int                         # 첫 번째 발주 id (예전 응답과 호환용, 새 코드는 order_ids 사용)
    order_ids: List[int] = []             # 생성된 발주 id 전부 (거래처 id 순)
    orders: List[OrderResponse] = []      # 생성된 발주 상세