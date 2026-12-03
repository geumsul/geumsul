# EC2 배포 (scripts/deploy_ec2.sh)

EC2 테스트 서버에서 최신 코드를 받아 다시 띄우는 스크립트입니다 (#98). 처음 설정(`.env`, RDS, 보안그룹)은 README의 "EC2 테스트 서버"를 먼저 보세요.

## 사용법

```bash
cd ~/geumsul                  # 레포 루트 (다른 폴더에서 실행해도 레포 루트로 이동함)
bash scripts/deploy_ec2.sh
```

## 하는 일 (순서대로, 하나라도 실패하면 그 단계에서 멈춤)

| 단계 | 내용 |
|---|---|
| 1/7 git pull | `git pull --ff-only` (충돌 나면 멈춤). 받은 커밋 목록 출력 |
| 2/7 사전 검사 | `curl`, Docker Compose 2.24 이상, `server/.env`의 `INTERNAL_API_TOKEN`·`CORS_ORIGINS`, 루트 `.env`의 `RDS_DATABASE_URL` **존재 여부만** 확인 (값은 출력 안 함) |
| 3/7 build | `docker compose -f docker-compose.yml -f docker-compose.ec2.yml build` |
| 4/7 alembic upgrade head | 새 이미지로 일회용 컨테이너를 띄워 RDS 마이그레이션. 실패하면 기존 서버는 그대로 둔 채 멈춤 |
| 5/7 alembic current | 현재 리비전 출력 (`... (head)` 이면 정상) |
| 6/7 up -d + 상태 확인 | `server`, `frontend` 컨테이너가 running 인지 확인 |
| 7/7 health check | `http://localhost:8000/api/v1/health` 가 응답할 때까지 최대 60초 대기 |

실패하면 이렇게 나옵니다.

```
❌ 실패: [2/7 사전 검사] server/.env 에 값을 넣어 주세요: INTERNAL_API_TOKEN (.env.example 참고)
```

## 비밀값

- `.env` 내용, `docker compose config`(환경변수가 펼쳐져 나옴), 서버 로그는 출력하지 않습니다.
- 서버가 안 뜨면 직접 확인: `docker compose -f docker-compose.yml -f docker-compose.ec2.yml logs --tail 50 server`

## 옵션 (환경변수)

| 변수 | 기본값 | 용도 |
|---|---|---|
| `SKIP_PULL=1` | `0` | pull 없이 지금 코드로 다시 배포 |
| `COMPOSE_FILES` | `docker-compose.yml docker-compose.ec2.yml` | 로컬 확인용: `COMPOSE_FILES=docker-compose.yml` (RDS 검사 생략) |
| `HEALTH_URL` | `http://localhost:8000/api/v1/health` | 헬스 체크 주소 |
| `HEALTH_RETRIES` | `30` | 헬스 체크 횟수 (2초 간격) |

예: `SKIP_PULL=1 bash scripts/deploy_ec2.sh`
