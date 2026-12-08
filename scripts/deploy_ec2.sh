#!/usr/bin/env bash
# EC2 테스트 서버 배포 (#98)
#
#   git pull → 사전 검사 → docker compose build (+ ai-batch) → alembic upgrade head → alembic current
#   → up -d → server/frontend(/caddy) 상태 확인 → /api/v1/health 확인
#
# 사용 (EC2, 레포 루트 어디서 실행해도 됨):
#   bash scripts/deploy_ec2.sh
#
# 중간에 하나라도 실패하면 그 자리에서 멈추고 "어느 단계"에서 멈췄는지 출력한다.
# 비밀값은 출력하지 않는다: .env 내용, docker compose config, 서버 로그는 찍지 않는다.
# (.env 는 키가 있는지만 검사하고 값은 읽어서 보여 주지 않음)
#
# 환경변수로 바꿀 수 있는 값 (보통은 기본값 그대로)
#   COMPOSE_FILES   기본 "docker-compose.yml docker-compose.ec2.yml" (로컬 확인용: "docker-compose.yml")
#   HEALTH_URL      기본 http://localhost:8000/api/v1/health
#   HEALTH_RETRIES  기본 30 (2초 간격)
#   SKIP_PULL=1     git pull 생략 (이미 받은 코드로 다시 배포할 때)
set -Eeuo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

COMPOSE_FILES="${COMPOSE_FILES:-docker-compose.yml docker-compose.ec2.yml}"
HEALTH_URL="${HEALTH_URL:-http://localhost:8000/api/v1/health}"
HEALTH_RETRIES="${HEALTH_RETRIES:-30}"
SKIP_PULL="${SKIP_PULL:-0}"
REQUIRED_SERVER_KEYS=(INTERNAL_API_TOKEN CORS_ORIGINS)

compose_args=()
for file in $COMPOSE_FILES; do
    compose_args+=(-f "$file")
done
dc() { docker compose "${compose_args[@]}" "$@"; }

STAGE="시작"
step() {
    STAGE="$1"
    echo
    echo "==== [$STAGE] ===="
}
fail() {
    echo "❌ 실패: [$STAGE] $*" >&2
    exit 1
}
trap 'echo "❌ 실패: [$STAGE] 단계에서 멈췄습니다 (종료 코드 $?, ${BASH_SOURCE[0]}:$LINENO)" >&2' ERR

# 파일에 "키=값"(값이 비어 있지 않음) 줄이 있는지. 값은 출력하지 않는다
has_key() {
    grep -Eq "^[[:space:]]*(export[[:space:]]+)?$2[[:space:]]*=[[:space:]]*[^[:space:]#]" "$1"
}

# ---------------------------------------------------------------- 1
step "1/7 git pull"
echo "브랜치: $(git rev-parse --abbrev-ref HEAD)"
before="$(git rev-parse --short HEAD)"
if [ "$SKIP_PULL" = "1" ]; then
    echo "SKIP_PULL=1 → pull 생략"
else
    git pull --ff-only
fi
after="$(git rev-parse --short HEAD)"
if [ "$before" = "$after" ]; then
    echo "코드 변경 없음: $(git log -1 --format='%h %s')"
else
    echo "업데이트: $before → $after"
    git log --format='  %h %s' "$before..$after"
fi

# ---------------------------------------------------------------- 2
step "2/7 사전 검사"
command -v curl >/dev/null || fail "curl 이 없습니다."
compose_version="$(docker compose version --short 2>/dev/null)" || fail "docker compose 를 실행할 수 없습니다."
compose_version="${compose_version#v}"
IFS=.- read -r major minor patch _ <<<"$compose_version"
# 2.24.4 이상 (docker-compose.ec2.yml 의 !reset, !override 문법)
if [ "${major:-0}" -lt 2 ] || { [ "$major" -eq 2 ] && { [ "${minor:-0}" -lt 24 ] || { [ "$minor" -eq 24 ] && [ "${patch:-0}" -lt 4 ]; }; }; }; then
    fail "Docker Compose 2.24.4 이상이 필요합니다 (현재 $compose_version)."
fi
echo "docker compose $compose_version"

[ -f server/.env ] || fail "server/.env 가 없습니다."
missing=()
for key in "${REQUIRED_SERVER_KEYS[@]}"; do
    if has_key server/.env "$key"; then
        echo "server/.env $key: 있음"
    else
        echo "server/.env $key: 없음 또는 빈 값"
        missing+=("$key")
    fi
done
[ "${#missing[@]}" -eq 0 ] || fail "server/.env 에 값을 넣어 주세요: ${missing[*]} (.env.example 참고)"

if [[ " $COMPOSE_FILES " == *" docker-compose.ec2.yml "* ]]; then
    { [ -f .env ] && has_key .env RDS_DATABASE_URL; } || fail "레포 루트 .env 에 RDS_DATABASE_URL 이 없습니다."
    echo ".env RDS_DATABASE_URL: 있음"
    # HTTPS(#153) 이후 프론트는 같은 주소의 /api 를 부른다. 예전 값(http://IP:8000)이 남아 있으면 8000 이 닫혀서 API 가 안 됨
    if has_key .env FRONTEND_API_URL; then
        echo "⚠️  .env 에 FRONTEND_API_URL 이 있습니다. HTTPS 적용 후에는 지우는 게 기본입니다 (docs/deploy-ec2.md HTTPS 참고)."
    fi
fi

# ---------------------------------------------------------------- 3
step "3/7 docker compose build"
dc build
# AI 예측 배치 이미지 (profiles: batch 라서 위 build 에 포함되지 않음, #149)
dc --profile batch build ai-batch

# ---------------------------------------------------------------- 4
# 새 이미지로 일회용 컨테이너를 띄워 마이그레이션 → 실패하면 기존 서버는 그대로 둔 채 멈춘다
step "4/7 alembic upgrade head"
dc run --rm server alembic upgrade head

step "5/7 alembic current"
dc run --rm server alembic current

# ---------------------------------------------------------------- 6
step "6/7 docker compose up -d + 상태 확인"
dc up -d
running="$(dc ps --status running --services)"
services=(server frontend)
if [[ " $COMPOSE_FILES " == *" docker-compose.ec2.yml "* ]]; then
    services+=(caddy)  # HTTPS 리버스 프록시 (#153)
fi
for service in "${services[@]}"; do
    if grep -qx "$service" <<<"$running"; then
        echo "$service: running"
    else
        fail "$service 컨테이너가 실행 중이 아닙니다. 확인: docker compose ${compose_args[*]} ps / logs --tail 50 $service"
    fi
done

# ---------------------------------------------------------------- 7
step "7/7 health check"
for ((i = 1; i <= HEALTH_RETRIES; i++)); do
    if body="$(curl -fsS --max-time 3 "$HEALTH_URL" 2>/dev/null)"; then
        echo "$HEALTH_URL → $body"
        break
    fi
    if [ "$i" -eq "$HEALTH_RETRIES" ]; then
        fail "$HEALTH_URL 응답 없음 ($((HEALTH_RETRIES * 2))초). 확인: docker compose ${compose_args[*]} logs --tail 50 server"
    fi
    sleep 2
done

trap - ERR
echo
echo "✅ 배포 완료: $(git log -1 --format='%h %s')"
