from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    alert_type: str          # LOW_STOCK(재고 부족) / SALES_SPIKE(판매 급증) / ABNORMAL_ORDER(이상 발주) 등
    message: str
    is_read: bool
    created_at: Optional[datetime] = None


class AlertUpdate(BaseModel):
    is_read: bool = True     # 기본은 '확인 처리'. false 로 보내면 다시 안 읽음으로


class AlertCountResponse(BaseModel):
    unread_count: int


class AlertReadAllResult(BaseModel):
    message: str
    updated: int             # 이번에 읽음 처리된 알림 수