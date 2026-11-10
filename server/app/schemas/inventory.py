from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


# 1. 재고 현황 (품목별 1줄, 한 번도 입고 안 된 품목도 수량 0으로 포함)
class InventoryResponse(BaseModel):
    product_id: int
    product_name: str
    unit: Optional[str] = None
    quantity: int
    safety_stock: int
    is_low_stock: bool                       # 현재 수량 <= 안전재고 (True 면 부족)
    last_updated: Optional[datetime] = None  # 한 번도 변동이 없었으면 null


# 2. 입고
class InventoryReceive(BaseModel):
    product_id: int
    amount: int = Field(gt=0, description="입고 수량 (1 이상)")
    notes: Optional[str] = Field(default="정상 입고", max_length=255)


# 3. 실사 조정 / 폐기
class InventoryAdjust(BaseModel):
    product_id: int
    amount: int = Field(description="변동 수량. 조정은 +/-, 폐기는 음수 (예: -3)")
    change_type: Literal["ADJUST", "DISCARD"]
    notes: Optional[str] = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def check_amount(self):
        if self.amount == 0:
            raise ValueError("변동 수량은 0일 수 없습니다.")
        if self.change_type == "DISCARD" and self.amount > 0:
            raise ValueError("폐기(DISCARD)는 음수로 입력해야 합니다. (예: -3)")
        return self


# 4. 입고/조정 결과
class InventoryChangeResult(BaseModel):
    message: str
    product_id: int
    current_quantity: int


# 5. 재고 변동 이력
class InventoryLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    change_type: str        # RECEIVE(입고) / ADJUST(실사 조정) / DISCARD(폐기)
    amount: int             # 변동량 (+/-)
    after_quantity: int     # 변동 후 수량
    notes: Optional[str] = None
    created_at: Optional[datetime] = None