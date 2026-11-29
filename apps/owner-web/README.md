# OrderFit 사장님 웹 (owner-web)

React + Vite + TypeScript. 지금은 Figma Make 시안을 옮겨온 상태라 데이터는 전부 mock임.

## 실행

Node.js 22.12 이상 필요 (`node -v`로 확인)

```bash
cd apps/owner-web
npm install
npm run dev
```

브라우저에서 http://localhost:5173 열면 됨. 로그인은 아무 이메일/비번이나 넣으면 넘어감.

## 명령어

| 명령어 | 하는 일 |
| --- | --- |
| `npm run dev` | 개발 서버 실행 (저장하면 바로 반영됨) |
| `npm run build` | 타입 검사 + 배포용 빌드 (`dist/`에 생김) |
| `npm run preview` | 빌드한 거 미리 보기 |

## 구조

```
apps/owner-web/
├── index.html
├── public/favicon.png
└── src/
    ├── main.tsx     진입점
    ├── App.tsx      화면 전부 (나중에 쪼갤 예정)
    └── index.css    전역 스타일
```

코드 안 `TODO` 주석 = API 연동하거나 팀이랑 정해야 하는 부분