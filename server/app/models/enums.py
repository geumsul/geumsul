"""여러 모델·스키마에서 같이 쓰는 Enum 모음.

DB 에는 native enum 이 아니라 VARCHAR + CHECK 로 저장한다 (native_enum=False, 팀 규칙).
값(value)이 그대로 DB 와 API 에 쓰인다. 예) ProductUnit.G → "g"
"""
import enum


class ProductUnit(str, enum.Enum):
    """품목 기본 단위. 재고·레시피·판매 차감이 모두 이 단위로 계산된다."""
    G = "g"      # 그램 (원두, 파우더, 설탕 …)
    ML = "ml"    # 밀리리터 (우유, 시럽, 생크림 …)
    EA = "ea"    # 개 (컵, 뚜껑, 빨대, 베이커리 …)


class ProductCategory(str, enum.Enum):
    """카페 재료 카테고리."""
    BEAN = "bean"        # 원두
    DAIRY = "dairy"      # 유제품 (우유, 생크림)
    SYRUP = "syrup"      # 시럽·소스
    POWDER = "powder"    # 파우더 (초코, 녹차 …)
    BAKERY = "bakery"    # 베이커리·디저트
    SUPPLY = "supply"    # 일회용품 (컵, 뚜껑, 빨대)
    ETC = "etc"          # 기타


class DraftItemLogChangeType(str, enum.Enum):
    """초안 수량 변경 이력의 종류 (#78)."""
    OWNER_EDIT = "OWNER_EDIT"              # 사장님이 수량을 고침 (PATCH /order-drafts/{id}/items/{item_id})
    REGENERATE_RESET = "REGENERATE_RESET"  # 재생성 때 추천 수량이 바뀌어 사장님 수정값을 초기화함 (서버가 기록)


class StoreEventType(str, enum.Enum):
    """매장 일정 유형 (#141). 판매 기록만으로는 알 수 없는 일정을 사장님이 미리 입력한다."""
    GROUP_ORDER = "GROUP_ORDER"  # 단체 주문: 그 날짜·메뉴 분류 예측에 +수량 (메뉴 개수)
    EVENT = "EVENT"              # 행사: 그 날짜·메뉴 분류 예측 × 배율
    CLOSED = "CLOSED"            # 휴무: 그 날짜 매장 전체 예측 0


# 화면 표시용 한글 이름 (GET /products/options 응답)
PRODUCT_UNIT_LABELS = {
    ProductUnit.G: "g",
    ProductUnit.ML: "ml",
    ProductUnit.EA: "개",
}

PRODUCT_CATEGORY_LABELS = {
    ProductCategory.BEAN: "원두",
    ProductCategory.DAIRY: "유제품",
    ProductCategory.SYRUP: "시럽·소스",
    ProductCategory.POWDER: "파우더",
    ProductCategory.BAKERY: "베이커리·디저트",
    ProductCategory.SUPPLY: "일회용품",
    ProductCategory.ETC: "기타",
}


def enum_values(enum_cls: type[enum.Enum]) -> list[str]:
    """SQLAlchemy Enum 이 이름(G) 대신 값(g)을 DB 에 저장하도록 할 때 쓴다."""
    return [member.value for member in enum_cls]