# 사장님용 웹(owner-web) 이미지
#   1단계: node 로 빌드 → 2단계: nginx 로 dist 정적 파일만 서빙
#
# API 주소는 "빌드할 때" JS 에 박힌다. (Vite 는 실행 중에 환경변수를 못 읽음)
#   docker build --build-arg VITE_API_BASE_URL=http://geumsul.duckdns.org:8000 .
# 주소를 바꾸면 반드시 다시 빌드해야 함 (docker compose up -d --build)

# ---- 1단계: 빌드 ----
FROM node:22-alpine AS build
WORKDIR /app

ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

# package*.json 만 먼저 복사 → 의존성이 안 바뀌면 npm ci 단계는 캐시 재사용
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# ---- 2단계: 서빙 ----
FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
