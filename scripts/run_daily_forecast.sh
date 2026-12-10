#!/usr/bin/env bash
# 매일 AI 예측 → 적재 → 발주 초안 생성 (#149). EC2 crontab 이 매일 06:00 KST 에 실행
#
#   1/3 사전 검사 + 중복 실행 방지 (flock)
#   2/3 ai-batch 컨테이너: 예측 파일 만들기 (AI_PREDICT_CMD)
#   3/3 server 컨테이너: scripts.run_forecast_pipeline 으로 적재 + 발주 초안 생성
#   → $LOG_DIR/runs.jsonl 에 실행마다 한 줄 기록, 전체 출력은 $LOG_DIR/forecast-YYYY-MM-DD.log
#
# 사용 (EC2, 레포 루트 어디서 실행해도 됨. 서버가 떠 있어야 함):
#   bash scripts/run_daily_forecast.sh
# crontab (서버 시간대가 UTC 일 때 21:00 UTC = 다음 날 06:00 KST):
#   0 21 * * * bash /home/ubuntu/geumsul/scripts/run_daily_forecast.sh >/dev/null 2>&1
#
# 비밀값은 출력하지 않는다
#   - 데모 사장님 계정: BATCH_ENV_FILE (기본 ~/.orderfit-batch.env, 레포 밖, chmod 600)
#       DEMO_EMAIL=...
#       DEMO_PASSWORD=...
#       DEMO_STORE_ID=...   (선택)
#   - INTERNAL_API_TOKEN: server/.env 의 값.
#       적재는 server 컨테이너가 env_file 로 읽고, ai-batch 에는 이 스크립트가 환경변수로만 넘긴다
#
# ai-batch 컨테이너가 받는 환경변수 (값은 -e 이름만 넘겨서 명령줄·로그에 안 남음):
#   ORDERFIT_SERVER / ORDERFIT_API_URL (http://server:8000), DEMO_EMAIL, DEMO_PASSWORD, INTERNAL_API_TOKEN, DEMO_STORE_ID
#   src.batch.daily_forecast(#169)는 ORDERFIT_SERVER 를 읽는다. ORDERFIT_API_URL 은 예전 이름이라 같이 넘김
#
# 환경변수로 바꿀 수 있는 값 (보통은 기본값 그대로)
#   COMPOSE_FILES   기본 "docker-compose.yml docker-compose.ec2.yml" (로컬 확인용: "docker-compose.yml")
#   LOG_DIR         기본 ~/orderfit-logs
#   BATCH_ENV_FILE  기본 ~/.orderfit-batch.env
#   AI_PREDICT_CMD  ai-batch 안(/app = ai-module)에서 실행할 예측 명령.
#                   기본: python -m src.batch.daily_forecast (서버 판매 → LightGBM → 적재 바디, #169)
#   FORECAST_FILE   예측 파일 이름 (공유 볼륨 forecast-data 안). 기본 daily_forecast.json
#   LOG_KEEP_DAYS   날짜별 로그 보관 일수. 기본 30
set -Eeuo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

COMPOSE_FILES="${COMPOSE_FILES:-docker-compose.yml docker-compose.ec2.yml}"
LOG_DIR="${LOG_DIR:-$HOME/orderfit-logs}"
BATCH_ENV_FILE="${BATCH_ENV_FILE:-$HOME/.orderfit-batch.env}"
FORECAST_FILE="${FORECAST_FILE:-daily_forecast.json}"
AI_PREDICT_CMD="${AI_PREDICT_CMD:-python -m src.batch.daily_forecast --out data/simulated/$FORECAST_FILE}"
LOG_KEEP_DAYS="${LOG_KEEP_DAYS:-30}"
API_URL_IN_DOCKER="http://server:8000"

compose_args=()
for file in $COMPOSE_FILES; do
    compose_args+=(-f "$file")
done
dc() { docker compose "${compose_args[@]}" "$@"; }

# KST-9 = UTC+9 (POSIX 표기라 서버에 시간대 데이터(tzdata)가 없어도 동작)
now_kst() { TZ=KST-9 date +%Y-%m-%dT%H:%M:%S%:z; }

# ---------------------------------------------------------------- 로그
mkdir -p "$LOG_DIR"
RUN_LOG="$LOG_DIR/forecast-$(TZ=KST-9 date +%F).log"
exec > >(tee -a "$RUN_LOG") 2>&1

STARTED_AT="$(now_kst)"
STAGE="시작"
STATUS="failed"
FORECAST_COUNT=null
DRAFT_COUNT=null
DRAFT_ID=null
DRAFT_CREATED=null

# 실행마다 runs.jsonl 에 한 줄 (값은 숫자·true/false·null 이거나 이 스크립트가 정한 문자열만)
record() {
    local success=false
    [ "$STATUS" = "success" ] && success=true
    printf '{"started_at":"%s","finished_at":"%s","status":"%s","success":%s,"stage":"%s","forecast_count":%s,"draft_count":%s,"draft_id":%s,"draft_created":%s,"log":"%s"}\n' \
        "$STARTED_AT" "$(now_kst)" "$STATUS" "$success" "$STAGE" \
        "$FORECAST_COUNT" "$DRAFT_COUNT" "$DRAFT_ID" "$DRAFT_CREATED" "$(basename "$RUN_LOG")" \
        >>"$LOG_DIR/runs.jsonl"
}
trap record EXIT

step() {
    STAGE="$1"
    echo
    echo "==== [$STAGE] $(now_kst) ===="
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
# 파일에서 키의 값 (마지막 줄, 앞뒤 따옴표 제거). 출력하지 말고 변수에만 담을 것
read_env_value() {
    sed -nE "s/^[[:space:]]*(export[[:space:]]+)?$2[[:space:]]*=[[:space:]]*//p" "$1" | tail -n 1 \
        | sed -E "s/[[:space:]]+\$//; s/^['\"]//; s/['\"]\$//"
}
# SUMMARY_JSON 한 줄에서 숫자·true/false·null 값 하나 꺼내기 (없으면 null)
json_value() {
    local value
    value="$(grep -oE "\"$2\": ?(-?[0-9]+|true|false|null)" <<<"$1" | head -n 1 | sed -E 's/^.*: ?//' || true)"
    echo "${value:-null}"
}

# ---------------------------------------------------------------- 1
step "1/3 사전 검사"
command -v flock >/dev/null || fail "flock 이 없습니다 (util-linux)."
exec 9>"$LOG_DIR/run_daily_forecast.lock"
if ! flock -n 9; then
    STATUS="skipped"
    echo "이미 실행 중이라 건너뜁니다."
    exit 0
fi

docker compose version --short >/dev/null 2>&1 || fail "docker compose 를 실행할 수 없습니다."
dc ps --status running --services | grep -qx server \
    || fail "server 컨테이너가 실행 중이 아닙니다. 먼저 bash scripts/deploy_ec2.sh"

if ! { [ -f server/.env ] && has_key server/.env INTERNAL_API_TOKEN; }; then
    fail "server/.env 에 INTERNAL_API_TOKEN 이 없습니다."
fi
echo "server/.env INTERNAL_API_TOKEN: 있음"

[ -f "$BATCH_ENV_FILE" ] || fail "$BATCH_ENV_FILE 이 없습니다 (DEMO_EMAIL, DEMO_PASSWORD)."
for key in DEMO_EMAIL DEMO_PASSWORD; do
    has_key "$BATCH_ENV_FILE" "$key" || fail "$BATCH_ENV_FILE 에 $key 가 없습니다."
    echo "$BATCH_ENV_FILE $key: 있음"
done

set -a
# shellcheck source=/dev/null
. "$BATCH_ENV_FILE"
set +a
INTERNAL_API_TOKEN="$(read_env_value server/.env INTERNAL_API_TOKEN)"
export INTERNAL_API_TOKEN
export DEMO_STORE_ID="${DEMO_STORE_ID:-}"

# ---------------------------------------------------------------- 2
# 어제 파일이 남아 있으면 예측이 안 돼도 옛 예측을 적재하게 되므로 먼저 지운다
step "2/3 AI 예측 (ai-batch)"
dc --profile batch run --rm -T \
    -e ORDERFIT_SERVER="$API_URL_IN_DOCKER" -e ORDERFIT_API_URL="$API_URL_IN_DOCKER" \
    -e DEMO_EMAIL -e DEMO_PASSWORD -e INTERNAL_API_TOKEN -e DEMO_STORE_ID \
    ai-batch sh -c "rm -f 'data/simulated/$FORECAST_FILE' && $AI_PREDICT_CMD"

# ---------------------------------------------------------------- 3
step "3/3 적재 + 발주 초안 생성 (server)"
if ! output="$(dc run --rm -T --no-deps -e DEMO_EMAIL -e DEMO_PASSWORD \
    server python -m scripts.run_forecast_pipeline \
    --server "$API_URL_IN_DOCKER" --file "/forecast/$FORECAST_FILE" --print-summary-json)"; then
    printf '%s\n' "${output:-}"
    fail "파이프라인 실패 (위 출력 참고)"
fi
printf '%s\n' "$output"

summary="$(grep '^SUMMARY_JSON ' <<<"$output" | tail -n 1 | cut -d' ' -f2- || true)"
[ -n "$summary" ] || fail "파이프라인 결과(SUMMARY_JSON)를 읽지 못했습니다."
inserted="$(json_value "$summary" inserted)"
updated="$(json_value "$summary" updated)"
DRAFT_ID="$(json_value "$summary" draft_id)"
DRAFT_CREATED="$(json_value "$summary" created)"
FORECAST_COUNT=$(( ${inserted/null/0} + ${updated/null/0} ))
if [ "$DRAFT_ID" = "null" ]; then DRAFT_COUNT=0; else DRAFT_COUNT=1; fi

# ---------------------------------------------------------------- 정리
find "$LOG_DIR" -maxdepth 1 -name 'forecast-*.log' -mtime +"$LOG_KEEP_DAYS" -delete || true

STAGE="완료"
STATUS="success"
echo
echo "✅ 완료: 예측 ${FORECAST_COUNT}건 적재, 초안 ${DRAFT_COUNT}개 (id ${DRAFT_ID}, 새로 만듦 ${DRAFT_CREATED})"
