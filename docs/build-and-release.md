# 빌드와 데이터 검증 절차 (Phase 4-5, D-024)

> 2026-11-18 · 상태: 로컬 빌드만 사용. **배포·CI 연결은 하지 않음** — Vercel·Cloudflare·GitHub Actions 연결은 별도 승인 후 진행.
> 2026-11-19 · Phase 5: FastAPI 서버(로컬, 6절)와 코드 분할(7절) 추가. 배포는 여전히 하지 않음(Phase 6 승인 대기, D-030).

## 1. 전체 흐름
```
[Python]  합성 데이터 생성 ─► 모델 학습·평가 ─► 서빙 아티팩트 export ─► 공개 게이트(verify)
          run_synthetic_pipeline.py      export_serving.py          publish_check.py
                                                 │
                                   artifacts/serving/synthetic/  (git 제외, 재생성 가능)
                                                 │  stage = verify → 복사 → 복사본 verify
[npm]     predev / prebuild ─► frontend/public/data/ (git 제외) ─► tsc + vite build ─► dist/
                                                 │
[브라우저] 앱 시작 ─► manifest + 6개 파일 내려받기 ─► 해시·dataset·model_version 검증 ─► 통과 시에만 화면 표시
```
- 공개 가능한 데이터는 `synthetic` 데이터셋뿐이다(D-011).
- 실데이터 아티팩트는 export 단계에서 막히고, 게이트에서 한 번 더 막힌다(dataset 표기 + 동결된 합성 카탈로그 이름 대조).

## 2. 필요한 환경
| 구성 | 버전 (현재 로컬) | 비고 |
|---|---|---|
| Python | 3.13.16 (`pyproject`: ≥ 3.12) | `requirements-lock.txt`가 고정 버전 목록 (Windows에서 생성) |
| Node.js / npm | 24.20.0 / 11.19.0 | `frontend/package-lock.json`로 고정 |
| 데이터 | 없음 | 합성 데이터는 시드(20261117)로 재생성되며 Kaggle 원본이 필요 없다 |

## 3. 로컬 절차
```bash
# 0) Python 환경 (최초 1회)
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-lock.txt   # macOS/Linux: .venv/bin/python
.venv/Scripts/python -m pip install -e .                       # src/ynb 패키지 (편집 모드)

# 1) 합성 데이터 생성 + 파이프라인 (data/synthetic/, reports/synthetic/ — git 제외)
.venv/Scripts/python -u scripts/run_synthetic_pipeline.py

# 2) 서빙 아티팩트 export (artifacts/serving/synthetic/ — git 제외)
.venv/Scripts/python -u scripts/export_serving.py --dataset synthetic

# 3) 프론트엔드 (게이트는 predev / prebuild에서 자동 실행)
cd frontend
npm ci
npm run dev          # predev: 게이트 stage → 개발 서버
npm run typecheck
npm test             # Vitest
npm run build        # prebuild: 게이트 stage → tsc → vite build → dist/
npm run preview      # dist 미리보기 (http://localhost:4173)
npm run test:e2e     # Playwright E2E: 운영 빌드(prebuild 게이트 포함) + 설치된 Chrome, 1440·375px (4-9)
```

**게이트 실행기** `frontend/scripts/run-gate.mjs`
- Python을 다음 순서로 찾는다: `$YNB_PYTHON` → `.venv` → `python3` → `python`.
- `PYTHONPATH=src`를 붙여 `scripts/publish_check.py`를 실행한다.
- 게이트가 실패하면 npm 스크립트도 실패하고 빌드가 멈춘다(종료 코드 ≠ 0).
- Python을 찾지 못한 경우도 실패로 처리한다.
- 게이트가 하는 일: `stage` = 원본 검증 → `frontend/public/data/`를 비우고 복사 → 복사본 재검증.

## 4. 검증 로직과 한계
**Python 게이트** (`verify_public_dir`, 테스트 18개)
- manifest 필수 필드
- `dataset == synthetic`(manifest와 모든 파일)
- 공개 파일 목록이 계약과 정확히 일치하고, 다른 파일·하위 폴더·JSON이 아닌 파일이 없음
- 파일별 SHA-256
- 모든 추천 레코드의 `model_version` == manifest
- neighbors·metrics의 버전
- 상품 이름 == 동결된 synthetic-v1 카탈로그

**브라우저 검증** (`frontend/src/data/loader.ts`, 테스트 12개)
- Python 게이트와 같은 항목을 다시 확인한다. 카탈로그 이름 대조는 빼고, 크기 비교와 상품 ID 참조 확인을 더했다.
- 한 항목이라도 실패하면 데이터를 하나도 돌려주지 않는다.
- 화면 상태는 셋으로 나뉜다.
  - **검증 실패**(`DataVerificationError`): 추천 없이 전체 차단 화면.
  - **불러오기 오류**(`DataLoadError`: 네트워크·404): 다시 시도 버튼.
  - **로딩**: 빈 타일 골격.

**한계 (그대로 기록)**
1. **위변조 방지가 아니다.** manifest도 같은 서버에서 받으므로, 파일과 manifest를 함께 바꿀 수 있는 사람은 검증을 통과시킬 수 있다. 이 검증이 잡는 것은 일부만 배포된 경우, 캐시가 섞인 경우, 파일이 손상된 경우, 빌드와 다른 데이터가 올라간 경우다. 진짜 위변조를 막으려면 서명(빌드 키로 manifest 서명 + 앱에 공개키 내장)이 필요하며, 현재는 범위 밖이다.
2. **‘합성 데이터’라는 보장은 Python 쪽에 있다.** 브라우저는 `dataset` 표기만 확인한다. 실데이터가 아님을 보장하는 근거는 다음 두 가지다.
   - export의 실데이터 접근 감시
   - 게이트의 동결 카탈로그 이름 대조
3. **결과가 옳다는 뜻은 아니다.** 검증은 “빌드 때 만든 데이터와 같다”는 것만 보장한다. 모델과 평가가 맞는지는 Python 테스트와 실험 기록이 담당한다.
4. **구조 검사는 화면이 쓰는 필드만** 한다. 전체 스키마 검증(pydantic)은 Python export 단계에서 한다.
5. 방문할 때마다 약 0.6MB를 받아 해시를 계산한다. `cache: no-cache`라서 바뀌지 않았으면 서버가 304로 응답한다. 검증에 걸리는 시간은 아직 측정하지 않았다(저사양 모바일 포함, 4-9에서 측정).
6. 사용자가 자기 브라우저에서 JS나 DOM을 바꾸는 경우는 범위 밖이다.

## 5. 향후 GitHub CI/CD 설계 (미적용 — 승인 필요)
같은 Python 게이트를 CI에서도 실행할 수 있게 구성했다. 예시 워크플로는 `docs/ci/frontend-ci.example.yml`에 두었다. `.github/`에 두지 않았으므로 실행되지 않는다.

1. `actions/setup-python` (3.13) → `pip install -r requirements-lock.txt`
2. `run_synthetic_pipeline.py` → `export_serving.py --dataset synthetic` → `pytest`
   - CI에는 실데이터가 없다. 저장소가 `data/`, `artifacts/`를 추적하지 않으므로, 실데이터를 읽으려 하면 감시 장치가 실패시킨다.
3. `actions/setup-node` (24) → `npm ci` → `npm run typecheck` → `npm test` → `npm run build`
   - `prebuild`에서 게이트가 실행된다. `YNB_PYTHON`은 setup-python의 python을 가리킨다.
4. 산출물(`frontend/dist/`)은 아티팩트로 보관한다. 배포 단계는 별도 승인 후 추가한다.

**확인이 필요한 위험**
- `requirements-lock.txt`가 Windows에서 생성되었다. Linux 러너에서 설치되는지 확인해야 한다.
- 다시 생성한 아티팩트가 로컬과 바이트 단위로 같다는 보장은 없다(LightGBM은 `deterministic=True`·`num_threads=4`·`seed=0`이지만 플랫폼과 버전 차이가 있을 수 있음).
  - 게이트는 내부 일관성을 검사하므로 빌드 자체는 안전하다.
  - 다만 model_version이 로컬과 달라질 수 있다.
  - 대안: 로컬에서 만든 아티팩트를 비공개 릴리스 자산으로 올리고, CI는 내려받아 게이트만 실행한다.
- private 저장소의 Actions 무료 사용량(월 분 단위 한도)을 사용 전에 공식 문서로 다시 확인한다.

## 6. Phase 5 — FastAPI 서버와 대체 동작 (D-018 A안, 2026-11-19)
상세: `server/README.md`.
```
[Python] export_serving.py ─► artifacts/serving/synthetic/        (공개 폴더: 브라우저용 6개 파일 + manifest)
                           └─► artifacts/serving/synthetic_server/ (서버 번들: 코사인 행렬·인기 순위·데모 고객 이력 + server_manifest)
[server] server/app.py ─ 시작 시 server_manifest 대조(synthetic·SHA-256) ─► GET /api/recommendations/{D01..D24}: M1·M0·M2 LIVE
[브라우저] PRECOMPUTED로 먼저 표시 ─► (VITE_API_URL 있으면) LIVE 요청 ─► 전부 검증 통과 시에만 교체, 아니면 PRECOMPUTED 유지
```
- export와 서버는 같은 함수(`ynb.serving.live`)로 목록을 만든다. export는 고객별 결과가 기존 일괄 계산과 같은지 스스로 검사한다(공개 파일 6개 해시가 Phase 5 전후 동일).
- 서버 번들은 공개 폴더 밖에 있어 공개 게이트의 "manifest에 없는 파일 차단" 규칙과 충돌하지 않는다. 브라우저에는 서버 번들이 배포되지 않는다.
- 프론트엔드의 서버 주소는 빌드 시 `VITE_API_URL`(공개 값)로만 넣는다. 없으면 서버를 부르지 않는다(현재 기본 빌드).
- 테스트: `pytest tests/test_server.py` · `npm test`(`tests/live.test.tsx`) · `npm run test:e2e:live`(실제 서버 + `VITE_API_URL` 빌드, `playwright.live.config.ts`, 출력 `dist-live/`).

## 7. 성능 — 페이지별 코드 분할 (2026-11-19)
- 홈은 첫 번들에 두고, 장바구니로 추천받기·비교·데이터와 평가·404는 `React.lazy` 청크로 분리했다. 첫 화면이 한가해지면(`requestIdleCallback`) 나머지 청크를 미리 받아 두므로 메뉴 이동은 기다리지 않는다.
- Motion은 `LazyMotion` + `m.*`로 바꿔 애니메이션 기능 코드(`domMax`)를 별도 청크로 뺐다(`strict`: `motion.*`를 쓰면 오류). 동작·애니메이션은 같다.
- 화면 동일성: 변경 전(HEAD 빌드)과 변경 후 빌드의 전체 페이지 스크린샷 10장(5개 경로 × 1440·375)이 **바이트 단위로 같다**.
- 측정: `node scripts/measure-load.mjs before=<url>,after=<url> 11 perf-results/first-load.json` (빈 캐시, 네트워크 60 ms·9 Mbps, CPU 4배 감속, 번갈아 측정).

| 첫 화면(/) 중앙값, 11회 | 변경 전 | 변경 후 |
|---|---|---|
| 첫 화면에 필요한 JS (gzip) | 175.2 KB (1개 파일) | **140.7 KB** (3개 파일, −20%) |
| 전체 JS 파일 (gzip, 미리 받기 포함) | 175.2 KB | 184.6 KB (9개 — 나중에 받는 청크 포함) |
| FCP | 924 ms | **848 ms** (−8%) |
| LCP | 2,240 ms | 2,152 ms (−4%) |
| 첫 추천 카드 표시 | 2,257 ms | 2,184 ms (−3%) |
| 데이터 JSON (gzip) | 74.8 KB | 74.8 KB |

- 빌드 크기(최소화): 변경 전 단일 570 KB → 변경 후 첫 화면 index 346 KB + 공용 lib 94 KB + jsx 9 KB, 나중에 받는 청크 motionFeatures 101 KB, Compare 14 KB, Playground 13 KB 등. 500 KB 경고는 사라졌다.
- **남은 병목:** 프로파일 결과 첫 카드 표시까지의 시간 대부분은 JS 실행이 아니라 브라우저의 스타일·레이아웃·페인트(약 1초, CPU 4배 감속 기준)다. 데이터 내려받기·검증은 약 0.45초(시작 약 0.85초 → 검증 완료 약 1.3초). 패키지 그래픽 그림자의 SVG 블러 필터 등 그리기 비용을 줄이면 더 빨라질 수 있지만, 화면 모양에 영향을 줄 수 있어 디자인 확인이 필요하다(이번 범위에서 제외).

## 8. Phase 6 측정용 배포 (D-030 A ①, 2026-11-19)

- 업로드 폴더: `.venv/Scripts/python server/tools/build_deploy.py` → `.deploy/api-spike/`(git 제외). 허용 목록 외 파일, 검증 안 된 번들, 공개 합성 카탈로그·데모 고객이 아닌 내용, 비밀 문자열, 비공개 경로 참조, 1 MB 초과 파일이 있으면 폴더를 지우고 멈춘다. 파일별 SHA-256은 `.deploy/api-spike.upload-manifest.json`.
- `vercel.json`: `framework: fastapi`, `regions: ["icn1"]`. 진입점 `main.py`(`from server.app import app`). uvicorn은 넣지 않는다.
- 배포는 업로드 폴더 사본을 **저장소 밖**에서 `vercel link` → `.env.local` 삭제 → `vercel deploy --prod` 순서로 한다(저장소 정보 미전송, Git 미연결).
- 측정: `.venv/Scripts/python server/tools/measure_remote.py --url <배포 주소> --label <이름>` → `server/results/vercel-icn1-*.json`. 결과 요약은 `server/results/ICN1-RESULTS.md`.

## 9. 정식 배포 (D-030 최종 승인, 2026-11-19)

| 프로젝트 | 주소 | 내용 |
|---|---|---|
| `your-next-basket` | https://your-next-basket.vercel.app | 정적 사이트(합성 데이터 공개 폴더 + 빌드 결과) |
| `your-next-basket-api` | https://your-next-basket-api.vercel.app | FastAPI 함수, 리전 icn1, 합성 서버 번들 |

다시 배포할 때(둘 다 Vercel CLI, Git 연결 없음, 업로드 사본은 저장소 밖에서 배포):
1. 서버: `.venv/Scripts/python server/tools/build_deploy.py --out .deploy/api` → `.deploy/api`를 저장소 밖으로 복사 → `vercel link --yes --project your-next-basket-api` → `.env.local` 삭제 → `vercel deploy --prod --yes`. 환경 변수 `YNB_ALLOWED_ORIGINS`(Production)는 프로젝트에 저장되어 있다.
2. 화면: `node frontend/scripts/build-site-deploy.mjs --api https://your-next-basket-api.vercel.app` → `.deploy/site`를 저장소 밖으로 복사 → `vercel link --yes --project your-next-basket` → `.env.local`·`.gitignore` 삭제 → `vercel deploy --prod --yes`.
   - 검사: 공개 게이트(stage + 빌드 결과 verify), 허용 파일 목록(index.html, assets/*.js|css, data/7개, vercel.json), 서버 주소 포함·로컬 주소 없음, 토큰 형식 문자열 없음, 합성 데이터.
   - `vercel.json`: 파일이 아닌 경로는 모두 `index.html`(React Router), `assets/` 1년 캐시, `data/` no-cache.
3. 배포 후 확인: `/api/health`의 `region: icn1`, 사이트에서 `data-live="live"`, CORS가 사이트 주소에만 열리는지.

**배포 기록**
- 2026-11-19 화면만 재배포(서버는 그대로): 커밋 `1bd30ea`까지의 화면 수정(D-031 평가 요약, 지표 쉬운 이름, 접기 위치 고정, 문구·글씨체 정리). 업로드 18개 파일, 검사 통과, 결제 요구 없음. 실제 주소에서 데스크톱·모바일 LIVE, 콘솔 오류 0건, 설정·토큰 경로는 파일 대신 `index.html`.
- 2026-11-19 화면만 재배포: 평가 결과 제목 문구 수정(커밋 `c3fe336`). 18개 파일, 검사 통과, 결제 요구 없음, 데스크톱·모바일 확인.
