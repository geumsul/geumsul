"""여러 스키마에서 같이 쓰는 타입."""
from decimal import Decimal
from typing import Annotated

from pydantic import Field, PlainSerializer

# 수량: DB numeric(12,3) 과 같은 범위 (정수부 9자리 + 소수 셋째 자리까지)
# - 요청: 2.5 / "2.5" 모두 허용, 소수 넷째 자리 이상은 422
# - 응답: Decimal 은 기본적으로 문자열("2.500")로 나가므로 JSON 숫자(2.5)로 바꿔서 내보낸다
#   (DB 저장·서버 계산은 Decimal 그대로, float 는 JSON 으로 내보낼 때만 사용)
Quantity = Annotated[
    Decimal,
    Field(max_digits=12, decimal_places=3),
    PlainSerializer(float, return_type=float, when_used="json"),
]


def format_quantity(value: Decimal | int) -> str:
    """에러 메시지용 수량 표기. Decimal("10.000") → "10", Decimal("2.500") → "2.5" """
    return format(Decimal(value).normalize(), "f")
