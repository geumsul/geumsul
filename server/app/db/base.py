"""ORM Base 정의만 둔다.

⚠️ 여기서 모델을 import 하면 순환 import 가 생긴다.
   (models/user.py → db/base.py → models/user.py ...)
   모델 등록은 app/models/__init__.py 에서 한다.
"""
from sqlalchemy.orm import declarative_base

Base = declarative_base()