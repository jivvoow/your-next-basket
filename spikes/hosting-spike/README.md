# Hosting Spike (D-002a 검증)

본 프로젝트 코드가 아니다. **0원 백엔드 호스팅을 검증하기 위한 일회용 최소 앱**이다.
- Instacart 데이터 없음, ML 의존성 없음 (FastAPI + uvicorn만)
- 모든 응답은 `source: "dummy"`이며 상품명도 `Dummy product …`
- 결과 기록: [RESULTS.md](RESULTS.md), 원시 측정값: `results/*.json`

```
hosting-spike/
├── backend/            # 배포 대상 (Vercel / Render 모두 이 폴더만 올림)
│   ├── main.py         # FastAPI app — /health, /api/recs, /api/basket/recs, /api/cpu-bench
│   ├── requirements.txt
│   ├── .python-version # 3.12 (Vercel 기본값과 동일)
│   └── tests/
├── static-demo/        # H3 대체 경로 검증: 정적 결과 먼저 → 백엔드 응답 시 교체
├── tools/measure.py    # 측정 스크립트 (표준 라이브러리만)
└── results/
```

## 엔드포인트
| 경로 | 용도 |
|---|---|
| `GET /health` | 플랫폼, Python 버전, `instance_id`, `request_index`(1이면 새 인스턴스의 첫 요청 = 콜드 스타트), 인스턴스 가동 시간, 메모리(RSS·최대 RSS·cgroup 한도, Linux만), CPU 수 |
| `GET /api/recs?customer=&k=` | 고객 추천 응답 모양의 더미 |
| `POST /api/basket/recs` | 장바구니 추천 응답 모양의 더미 |
| `GET /api/cpu-bench` | 고정 연산량으로 CPU 할당 비교 (0.1 CPU vs 1 vCPU) |

모든 응답 헤더: `X-Process-Time-Ms`(서버 처리 시간), `X-Instance-Id`.

## 로컬 실행 (H3 경로)
```bash
python -m venv .venv && .venv/Scripts/pip install -r backend/requirements.txt httpx pytest
cd backend && ../.venv/Scripts/python -m pytest -q
../.venv/Scripts/python -m uvicorn main:app --port 8000
# 다른 터미널
.venv/Scripts/python tools/measure.py --url http://127.0.0.1:8000 --label local
cd static-demo && python -m http.server 5500   # http://localhost:5500/?api=http://127.0.0.1:8000
```

## Vercel Hobby 배포
1. 터미널에서 `npx vercel login` (브라우저 로그인 — 직접 진행)
2. `cd backend && npx vercel deploy` → 프로젝트 이름 지정, 설정은 기본값
   - Vercel이 `requirements.txt` + `main.py`의 `app`을 감지해 FastAPI 함수로 배포
   - `--prod`는 쓰지 않아도 됨 (미리보기 URL로 충분). 단, 미리보기 URL에 Vercel 인증 보호가 켜져 있으면 외부 요청이 막힐 수 있음 → 결과에 기록
3. `python tools/measure.py --url https://<배포URL> --label vercel-first`

## Render Free 배포
Render는 공식 문서상 **Git 저장소 연결**로 배포한다 → 이 폴더를 별도 GitHub 저장소로 올려야 함 (오너 승인 필요).
- New → Web Service → 저장소 선택, Root Directory `backend`
- Language `Python 3`, Build `pip install -r requirements.txt`, Start `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Instance Type **Free**

## 측정 절차 (두 플랫폼 공통)
| 측정 | 방법 |
|---|---|
| 첫 요청(콜드) | 서비스를 일정 시간 방치한 뒤 `measure.py` 실행. Render는 15분 초과 방치. Vercel은 유휴 후 인스턴스 회수 시점이 문서에 없으므로 15분·1시간 두 조건으로 측정. 결과의 `hit_fresh_instance`가 true인 측정만 콜드로 인정 |
| 반복 횟수 | 콜드 3회 이상, 시간대 다르게 |
| 일반 요청 | `measure.py`의 warm 30회 p50/p95 |
| 메모리 | `/health`의 `rss_mb`, `peak_rss_mb`, `cgroup_limit_mb` |
| 정적 대체 | `static-demo`에서 `?api=` 를 존재하지 않는 주소로 두고 "연결할 수 없음" 표시 확인 |
