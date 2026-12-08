# 사장님용 웹(owner-web) 이미지
#   1단계: node 로 빌드 → 2단계: nginx 로 dist 정적 파일만 서빙
#
# API 주소는 "빌드할 때" JS 에 박힌다. (Vite 는 실행 중에 환경변수를 못 읽음)
#   docker build --build-arg VITE_API_BASE_URL=http://localhost:8000 .
#   "/" 이면 같은 주소의 /api 를 부른다 (EC2 는 Caddy 뒤라서 "/", docker-compose.ec2.yml, #153)
# 주소를 바꾸면 반드시 다시 빌드해야 함 (docker compose up -d --build)

# ---- 1단계: 빌드 ----
FROM node:22-alpine AS build
WORKDIR /app

ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

# true: mock 데이터 (기본값, 백엔드 없어도 화면 확인 가능) / false: 실제 백엔드로 요청
#   docker build --build-arg VITE_USE_MOCK=false .
ARG VITE_USE_MOCK=true
ENV VITE_USE_MOCK=${VITE_USE_MOCK}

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
