# OrderFit 사장님 웹 (owner-web)

카페 사장님용 AI 자동발주 웹. React + Vite + TypeScript

MVP 범위: 업종은 카페만 (매장 등록 때 `business_type="cafe"`로 고정), 입고는 한 번에 확인 (부분 입고 없음), 만료된 초안은 안 보여줌

## 실행

Node.js 22.12 이상 필요 (`node -v`로 확인)

```bash
cd apps/owner-web
npm install
npm run dev
```

브라우저에서 http://localhost:5173 열면 됨. mock 모드에선 아무 이메일/비번이나 넣으면 로그인됨.

## mock ↔ 실제 API 바꾸기

기본은 mock 모드라 백엔드 없어도 화면 다 볼 수 있음.

실제 백엔드에 붙이려면 `.env.example` 복사해서 `.env.local` 만들고 값 바꾸기

```bash
VITE_USE_MOCK=false
VITE_API_BASE_URL=http://localhost:8000
```

바꾼 다음엔 `npm run dev` 다시 켜야 적용됨

### 판매 데이터 CSV 형식

메뉴 단위로 올림. 재료 사용량은 메뉴·레시피에 적은 양으로 계산함

```csv
판매일자,메뉴명,판매수량
2026-11-30,아메리카노,42
2026-11-30,카페라떼,18
```

### 빈 데이터 · 에러 · 로딩 화면 확인

mock 모드면 왼쪽 아래에 `MOCK 정상 | 빈 데이터 | 에러 | 느리게` 버튼 뜸. 누르면 모든 화면이 그 상태로 바뀜
(주소에 `?mock=empty`, `?mock=error`, `?mock=slow` 붙여도 똑같음)

## 명령어

| 명령어 | 하는 일 |
| --- | --- |
| `npm run dev` | 개발 서버 실행 (저장하면 바로 반영됨) |
| `npm run build` | 타입 검사 + 배포용 빌드 (`dist/`에 생김) |
| `npm run preview` | 빌드한 거 미리 보기 |

## 구조

```
apps/owner-web/src/
├── App.tsx          로그인 → 매장 등록 → 대시보드 흐름
├── types.ts         데이터 타입
├── api/             데이터 요청은 전부 여기서 (mock / 실제 API 바꾸는 곳)
│   ├── client.ts    fetch, 토큰, mock 설정
│   └── index.ts     화면에서 부르는 함수들 (itemsApi.list 등)
├── mocks/           가짜 데이터 (api/ 에서만 import)
├── pages/           화면 하나당 파일 하나
├── layouts/         사이드바 + 상단바
├── components/      여러 화면에서 같이 쓰는 것 (아이콘, 배지, 로딩/에러/빈 화면)
├── hooks/useAsync.ts  API 불러올 때 로딩·에러 상태 관리
└── utils/format.ts  날짜, 금액 표시
```

### 규칙

- 화면(pages, components, layouts)에서 `fetch` 직접 쓰거나 `mocks/` import 하지 않기. 꼭 `api/` 함수로 부르기
- 새 API 붙일 때: `api/index.ts`에 함수 추가 → mock이면 `mocks/`, 아니면 `request()`
- 코드 안 `TODO` = API 명세 맞추거나 팀이랑 정해야 하는 부분
