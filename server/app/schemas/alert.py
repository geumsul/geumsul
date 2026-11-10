from pydantic import BaseModel
from datetime import datetime

class AlertResponse(BaseModel):
    id: int
    store_id: int
    alert_type: str
    message: str
    is_read: bool
    created_at: datetime

    class Config:
        from_attributes = True