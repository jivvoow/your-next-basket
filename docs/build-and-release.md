# 빌드와 데이터 검증 절차 (Phase 4-5, D-024)

> 2026-11-18 · 상태: 로컬 빌드만 사용. **배포·CI 연결은 하지 않음** — Vercel·Cloudflare·GitHub Actions 연결은 별도 승인 후 진행.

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
