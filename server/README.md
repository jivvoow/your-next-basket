# Phase 5 — FastAPI 데모 서버 (D-018 A안)

> 2026-11-19 · 상태: **로컬 구현·측정 완료, 배포하지 않음** (Phase 6은 별도 승인)
> 데이터: **합성 데이터(synthetic-v1)만** (D-011). 실데이터·실제 모델 파일은 읽지도 올리지도 않는다.

## 1. 무엇을 하는가
| 섹션 | 모델 | 출처 | 어디서 |
|---|---|---|---|
| 다시 구매 (기본) | M1 구매 습관 기반 | **LIVE** | 이 서버가 요청마다 계산 |
| 다시 구매 (기준선) | M0 인기 상품 기반 | **LIVE** | 이 서버 (순위표 조회) |
| 다시 구매 (비교) | M3-B 구매 패턴 AI | PRECOMPUTED | 브라우저가 manifest로 검증한 정적 파일 (LightGBM은 서버에서 import하지 않음) |
| 새롭게 발견 | M2 함께 구매하는 상품 (코사인 + 최근성) | **LIVE** | 이 서버가 요청마다 계산 |
| 장바구니로 추천받기 | 코사인 이웃 표 | BROWSER | 브라우저 (변경 없음) |

- 계산 코드는 export와 **같은 함수**다: `src/ynb/serving/live.py` (`LiveCore.m1_items / m0_items / m2_items`). export는 PRECOMPUTED로, 서버는 LIVE로 같은 레코드를 만든다.
- 테스트가 24명 전원 × 3개 목록에서 **LIVE = PRECOMPUTED**(출처 표시만 다름)를 확인한다.

## 2. 실행
```bash
# 0) 합성 export (서버 번들도 함께 생성: artifacts/serving/synthetic_server/, git 제외)
PYTHONPATH=src .venv/Scripts/python -u scripts/export_serving.py --dataset synthetic
# 1) 서버
.venv/Scripts/python -m pip install -r server/requirements.txt
.venv/Scripts/python -m uvicorn server.app:app --port 8000        # 또는: cd frontend && npm run api
# 2) 프론트엔드가 서버를 쓰게 하려면 (공개 값, 비밀 아님)
cd frontend && VITE_API_URL=http://127.0.0.1:8000 npm run dev
```
| 환경 변수 | 기본값 | 의미 |
|---|---|---|
| `YNB_BUNDLE_DIR` | `artifacts/serving/synthetic_server` | 서버 번들 위치 |
| `YNB_ALLOWED_ORIGINS` | `http://localhost:5173,4173,4180` | CORS 허용 출처 (GET만) |
| `VITE_API_URL` (프론트엔드 빌드) | 없음 | 없으면 서버를 부르지 않고 PRECOMPUTED만 사용 |

## 3. API
- `GET /api/health` → `status`, `dataset`, `model_versions`(M0·M1·M2), `startup_ms`(import·번들 로드), `memory_mb`, `region`
- `GET /api/recommendations/{demo_id}` (`D01`–`D24`) → `repeat.M1`, `repeat.M0`, `discovery.M2_cosine` (각 10개, `provenance: "LIVE"`), `timing_ms`. 헤더 `Server-Timing`, `Cache-Control: no-store`
- 모르는 ID·형식 오류 → 404 / 번들 없음·변조·실데이터 표시 → **모든 엔드포인트 503** (프로세스는 죽지 않음) / GET 외 → 405

## 4. 서버 번들 (export가 생성)
`artifacts/serving/synthetic_server/` — 공개 폴더(`frontend/public/data/`) **밖**:
- `server_bundle.npz` — 코사인 행렬(CSR), 상품 목록, 인기 순위·횟수 (167 KB)
- `server_bundle.json` — λ, K, model_version, 상품명, 데모 고객 24명의 합성 구매 이력 (49 KB)
- `server_manifest.json` — 두 파일의 SHA-256·크기, `dataset: synthetic`, model_version
- 서버는 시작할 때 이 manifest와 대조한다. `dataset ≠ synthetic`, 해시 불일치, 다른 파일이 섞이면 시작은 하지만 503만 응답한다.

## 5. 브라우저 쪽 대체 동작 (`frontend/src/lib/liveApi.ts`, `useLiveRecs.ts`)
1. 화면은 **항상 검증된 PRECOMPUTED 목록으로 먼저 그린다** (기존과 같음).
2. `VITE_API_URL`이 있으면 선택한 고객의 LIVE 목록을 요청한다 (제한 시간 8초).
3. 다음을 **모두** 통과해야 LIVE로 바꾼다: `dataset = synthetic` · 같은 고객 · 목록 3개·각 10개 · rank 1..10 · 카탈로그 상품 · `provenance = LIVE` · model_version = manifest · 이유 정합성 검사(`verifyReason`) · **같은 버전의 검증된 스냅샷과 같은 레코드**.
4. 하나라도 실패하면(서버 없음, 네트워크 오류, 시간 초과, HTTP 오류, 변조된 응답) PRECOMPUTED를 그대로 두고 콘솔 경고만 남긴다. 검증되지 않은 레코드는 화면에 나오지 않는다.
5. 출처 줄(`LIVE · M1-… ✓ manifest 확인`)과 상세 패널의 출처 값이 실제 출처를 표시한다. 화면 디자인은 바뀌지 않는다.

## 6. 로컬 측정 (2026-11-19, `server/tools/measure.py` → `server/results/local.json`)
Windows 개발 PC, loopback, Python 3.13. **Vercel 수치가 아니다.**

| 항목 | 결과 (중앙값, 최대) |
|---|---|
| 프로세스 시작 → 첫 응답 (콜드 스타트) | **1.65 s**, 2.17 s (5회) |
| └ import (numpy·pandas·scipy·fastapi·ynb) | 1.15 s |
| └ 번들 로드·검증 (SHA-256 포함) | 16 ms |
| └ 첫 요청 | 67 ms (두 번째 요청 56 ms — 첫 요청 지연 거의 없음) |
| import 비용: M1만 필요한 의존성 → 실제 서버(scipy + M2 코드 추가) | 1.23 s → 1.49 s (**+약 0.26 s**, 측정 잡음 있음) |
| 웜 요청 (순차 240회) | 56 ms, p95 73 ms |
| └ 서버 계산 M1 / M0 / **M2** | 17.8 / 3.4 / **31.2 ms** (p95 21.9 / 4.9 / 37.1) |
| 응답 크기 | 8.9 KB |
| 메모리 (RSS) | 시작 직후 116 MB → 웜 실행 후 131 MB |
| 처리량 (단일 프로세스) | 약 15–16 요청/초 (동시 1·5·10 모두 비슷 — 계산이 GIL을 점유) |

**해석**
- M2 서버 계산의 추가 비용은 요청당 약 30 ms, import 약 0.26 s, 번들 167 KB. 합성 카탈로그(400개 상품)라 코사인 표가 작다.
- 3-11 스파이크(더미, 실데이터 규모)의 로컬 M1 import는 약 1.0 s, RSS 96 MB였다. 이번 서버는 import 약 +0.15 s, RSS 약 +20–35 MB.
- **Vercel 콜드 스타트는 측정하지 않았다**(배포 금지). 스파이크의 Vercel M1 콜드 스타트는 2.55–2.78 s, M3-B는 5.4–5.9 s였다. 이번 서버는 M1에 가까운 2.6–3.5 s로 **추정**한다.
- **위험:** 스파이크에서 scipy를 포함한 M3 배포는 콜드 스타트 때 "Runtime dependencies installed"(약 2 s)가 관찰됐다. 이번 서버도 scipy를 쓰므로 같은 현상이 생길 수 있다. 실제 값은 측정용 배포로만 확인할 수 있다 (Phase 6 승인 요청에 포함).
- 콜드 스타트가 길어도 화면은 PRECOMPUTED로 바로 그려지므로 사용자는 기다리지 않는다. LIVE는 도착·검증 후 교체된다.

## 7. 테스트
- Python `tests/test_server.py` (12개): LIVE = PRECOMPUTED(24명 × 3목록), health의 버전 = 공개 manifest, 404 5종, CORS(허용 출처만), 405, 변조 번들 → 503, 실데이터 표시·다른 파일 → 거부, 번들 없음 → 503, LightGBM 미import
- Vitest `frontend/tests/live.test.tsx` (18개): 응답 검증 거부 10종, 시간 초과·HTTP·네트워크·JSON 오류, LIVE 표시, 대체 동작 3종, 서버 미설정 시 요청 없음
- Playwright `frontend/e2e-live/` (5개 × 1440·375): **실제 서버**로 LIVE 표시, HTTP 500·연결 실패·변조 응답 시 PRECOMPUTED 유지, 느린 서버(1.5 s)에서도 목록 즉시 표시 → LIVE 교체. 실행: `cd frontend && npm run test:e2e:live`

## 8. 남은 한계
- Vercel(또는 다른 호스트)에서의 콜드 스타트·메모리·리전 지연은 미측정. 위 수치는 로컬 기준이다.
- 서버는 데모 고객 24명만 계산한다. 임의 장바구니·새 고객 계산은 없다 (장바구니로 추천받기는 계속 BROWSER).
- LIVE 결과가 스냅샷과 같아야만 표시하므로, LIVE의 가치는 "서버에서 실제로 계산한다"는 구조 시연이다. 모델·데이터가 바뀌면 export와 서버 번들을 함께 다시 만든다 (model_version으로 묶임).
- `/compare` 페이지는 계속 PRECOMPUTED를 쓴다 (나란히 비교·지표 표는 정적 파일 기준).
- 요청 제한(rate limit)은 없다. 공개 배포 전 호스트 기능이나 간단한 제한을 검토한다.
