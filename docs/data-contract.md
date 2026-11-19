# 데이터 계약 — 서빙 아티팩트 (Phase 4-1)

> 생성: `scripts/export_serving.py --dataset synthetic` → `artifacts/serving/synthetic/` (Git 미추적, 빌드 시 `frontend/public/data/`로 복사)
> 스키마: `src/ynb/serving/schema.py` (pydantic, 추가 필드 금지) · 테스트: `tests/test_serving_export.py`
> **모든 파일은 `dataset` 필드를 가지며 공개 빌드는 `"synthetic"`만 허용한다 (D-011).** manifest·모델 버전·공개 게이트: Phase 4-2 (아래 4절).

## 파일
| 파일 | 내용 | 화면 |
|---|---|---|
| `products.json` | 400개 상품: id, 이름, aisle, department, 아이콘 키, 인기 순위 | 전체 |
| `categories.json` | 14개 카테고리와 aisle, 아이콘 키 | 필터, 카드 그래픽 |
| `customers.json` | 데모 고객 24명(단골형·탐색형·이력 짧음·이력 김 각 6명): 프로필, 자주 산 상품, 최근 주문 3개, **실제 다음 장바구니(평가용 정답, 합성)** | 추천 화면 |
| `recommendations.json` | 고객별 재구매 섹션(M1·M3-B·M0)과 발견 섹션(M2 코사인) 각 10개 + 이유 | 추천 화면, 모델 전환 |
| `neighbors.json` | 상품별 코사인 상위 20 이웃(소수 6자리) + 인기도 순위 | 장바구니 놀이터 (BROWSER) |
| `metrics.json` | 합성 Validation 전체에 대한 M0·M1·M3-B·M2 지표, 짝지은 차이, 안내 문구 | 모델 비교 화면 |
| `manifest.json` | 데이터셋·버전, 입력(설정·데이터) SHA-256, 모델별 `model_version`, 파일별 SHA-256·크기, git 커밋, 생성 시각 | 로더 검증 |

개발용 `export_info.json`은 공개 폴더 **밖**(`artifacts/serving/synthetic_export_info.json`)에 둔다 — 공개 폴더에는 manifest에 적힌 파일만 있어야 한다.

## 추천 레코드 (`RecItem`)
| 필드 | 의미 |
|---|---|
| `rank` | 1..K (K = 10) |
| `product_id` | `products.json`에 반드시 존재 |
| `score` | **추천 점수 — 확률 아님** (`score_note`에 명시). 모델마다 척도가 다르므로 모델 간 비교 금지 |
| `source` | `personal` · `item_cf` · `popularity` · `popularity_fallback` |
| `provenance` | `PRECOMPUTED` (정적 파일은 전부) · `LIVE` (Phase 5 서버 응답: M1·M0·M2) · `BROWSER` (놀이터) |
| `model_version` | 이 목록을 만든 모델의 버전 — manifest의 같은 모델 버전과 같아야 함 |
| `reason` | 화면 문장. 점수 계산에 쓰인 값으로만 생성 |
| `reason_detail` | 문장의 근거 값 — M1: freq·n_orders·orders_since_last·λ / M0: 순위·주문 수 / M2: 기여 상품·기여 비율(소수 6자리, 문장은 이 값으로 생성) / M3-B: TreeSHAP 상위 양의 기여 + `base_value`(bias)·`contrib_sum`(전체 피처 기여 합, base_value + contrib_sum = score) — 4-7에서 추가 |

## 내보낼 때 자동 검사 (실패하면 내보내지 않음)
- 리스트마다 정확히 K개, 중복 없음, rank 1..K
- 발견 섹션에 고객이 이미 산 상품 없음
- M1 이유의 숫자 = 점수 계산 입력값
- M3-B: TreeSHAP 기여 합 + 기준값 = 실제 점수 (오차 < 1e-6)
- 모든 상품 id가 카탈로그에 존재
- 실데이터 접근 0건 (audit hook + 실데이터 기본 경로 차단)

## 장바구니 놀이터 규칙 (BROWSER, JS가 그대로 재현)
`src/ynb/recommend/session.py` — 담은 상품을 product_id 오름차순으로 순회하며 이웃 유사도 합산 → 담은 상품 제외 → 점수 내림차순·product_id 오름차순 → 부족하면 인기도로 보충 → 기여 상품 = 가장 큰 단일 유사도. 골든 테스트: `tests/golden/playground_cases.json` (30개 장바구니, 필요한 이웃만 포함한 자기완결 파일, 합성 데이터라 공개 가능).

## 4. manifest와 모델 버전, 공개 게이트 (Phase 4-2)
**model_version** = `<모델>-<sha256 앞 12자리>` — 모델이 학습한 결과물 + 설정 + 학습 데이터 지문(합성 데이터 manifest 해시)의 해시.

| 모델 | 해시에 들어가는 것 |
|---|---|
| M0 | 인기도 순위 |
| M1 | λ + fallback 인기도 순위 |
| M2_cosine | 코사인 유사도 행렬(값·인덱스) + 상품 목록 + 가중 방식·λ |
| M3_B | LightGBM 모델 문자열(최적 반복까지) + 후보 생성용 조건부 확률 행렬 + 피처 목록 |
같은 데이터·설정이면 같은 버전이 나온다 (재현성 테스트).

**공개 게이트** `scripts/publish_check.py verify|stage` — 실패하면 종료 코드 2로 빌드 차단 (Phase 4-5에서 npm `prebuild`에 연결). 프론트엔드 로더도 같은 규칙으로 manifest를 대조한다 (4-5 구현).

| 차단 조건 | 테스트 |
|---|---|
| manifest 없음 / 필수 필드 누락 (dataset, dataset_version, models, files, inputs 등) | `test_missing_manifest_is_blocked`, `test_manifest_missing_required_field_is_blocked[*]` |
| manifest 또는 파일의 dataset이 synthetic이 아님 | `test_manifest_dataset_not_synthetic_is_blocked`, `test_file_dataset_not_synthetic_is_blocked` |
| 파일 SHA-256이 manifest와 다름 (변조) | `test_tampered_artifact_is_blocked` |
| 추천 레코드·이웃 표의 model_version이 manifest와 다름 | `test_record_model_version_mismatch_is_blocked`, `test_neighbors_model_version_mismatch_is_blocked` |
| manifest에 없는 파일·하위 폴더·JSON 아닌 파일 (실데이터 결과물 유입) | `test_stray_real_data_output_is_blocked`, `test_non_json_model_file_is_blocked`, `test_subdirectory_is_blocked` |
| 상품명이 고정된 synthetic-v1 카탈로그와 다름 (실제 상품명 유입) | `test_real_product_name_is_blocked` |

`stage`는 `artifacts/serving/synthetic`만 원본으로 허용하고, 복사 전후 두 번 검증한다. `frontend/public/data/`는 Git 미추적.


## 4-7 추가: 이유 ↔ 계산 정합성 (2026-11-18)
- export는 모든 추천의 이유를 **독립적으로 다시 계산**해 대조하고, 하나라도 다르면 실패한다 (`src/ynb/serving/verify_reasons.py`).
  - M1: 고객 이력에서 Σλ^(n−o)·구매 횟수·마지막 구매 시점을 단순 반복문으로 재계산 → score·detail·문장 일치
  - M2: 이력 가중치 × 코사인 유사도 열로 점수 재계산 → score(상대 1e-5)·최대 기여 상품·기여 비율·문장 일치, 이미 산 상품 아님
  - M3-B: bias + 전체 SHAP 기여 = score(1e-6), 표시한 기여 = 양의 기여 중 템플릿 있는 상위 항목, 문장 일치
  - M0: 인기 순위·주문 수 = 순위표, 문장 일치
- 브라우저(`frontend/src/lib/verifyReason.ts`)는 아티팩트만으로 가능한 검사(문장 재생성, 값 범위, M3 합계)를 반복하고, 불일치한 항목은 이유를 숨긴다.
- M2 문장의 목적격 조사는 상품명 마지막 글자의 받침으로 '을/를'을 고른다 (`explain.object_particle`). 판단할 수 없는 글자(영문 등)는 '을(를)'.


## Phase 5 추가: 서버 번들과 LIVE 응답 (2026-11-19)
- export가 `artifacts/serving/synthetic_server/`(공개 폴더 밖)에 `server_bundle.npz`(코사인 CSR·상품 목록·인기 순위·횟수), `server_bundle.json`(λ·K·model_version·상품명·데모 고객 24명의 합성 이력), `server_manifest.json`(SHA-256·크기·`dataset: synthetic`)을 쓴다.
- `GET /api/recommendations/{demo_id}` 응답의 레코드는 위 `RecItem`과 같은 스키마이고 `provenance`만 `LIVE`다. 브라우저는 같은 model_version의 정적 레코드와 출처 외 모든 필드가 같을 때만 LIVE를 표시한다(`frontend/src/lib/liveApi.ts`).
- M3-B는 서버 응답에 없다(항상 PRECOMPUTED).
