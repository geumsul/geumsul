# 금솔 (Geumsul)

머신러닝 기술을 이용하여 발주량을 자동 예측·생성하는 소상공인 재고관리 서비스

## 팀원
- 문승범 -
- 김동성 -
- 김우종 -
- 이준규 -

## 프로젝트 구조

```
geumsul/
├── apps/
│   ├── mobile/        # 모바일앱 (사장님용 - AI 발주 초안 승인)
│   └── admin-web/      # 관리자웹 (운영자용 대시보드)
├── ai-module/          # AI 학습모듈 (수요예측 / 이상 발주 탐지)
│   ├── data/           # raw / simulated / processed 데이터
│   ├── notebooks/       # EDA, 실험용 노트북
│   ├── src/             # ingestion / features / models / rules / inference
│   ├── api/             # 모델 서빙용 API
│   └── models/          # 학습된 모델 아티팩트
├── server/             # 공통 백엔드 API (필요 시)
├── docs/               # API 스펙, DB 스키마, 아키텍처, 회의록
└── infra/              # 배포/인프라 (Docker, CI/CD 등)
```

## 핵심 AI 기술
- LightGBM / XGBoost 기반 수요예측
- 규칙 기반 발주 자동화 로직
- Isolation Forest 기반 이상 발주 패턴 탐지
- (추후) LSTM 등 딥러닝 고도화

## 데이터 소스
- 공공데이터포털 소상공인 상권정보 API
- 기상청 API
- KAMIS 식자재 가격 API
- 자체 설계 시뮬레이션 데이터 (판매/재고)
