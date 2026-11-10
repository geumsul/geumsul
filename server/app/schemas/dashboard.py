from pydantic import BaseModel

class DashboardSummaryResponse(BaseModel):
    pending_drafts_count: int     # 승인 대기 중인 AI 발주 초안 개수
    low_stock_count: int          # 안전재고 아래로 떨어진 위험 품목 개수
    today_sales_revenue: int      # 오늘 발생한 총 매출액
    pending_orders_count: int     # 발주 넣고 아직 도착 안 한(입고 대기) 건수

    class Config:
        from_attributes = True