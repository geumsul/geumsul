/// <reference types="vite/client" />

// .env에 넣는 값들 (.env.example 참고)
interface ImportMetaEnv {
  readonly VITE_USE_MOCK?: string;
  readonly VITE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
