# Phase 4 (Interactive Prototype) 구현 계획

> 2026-11-17 · 상태: **4-0~4-3 완료 · 4-4 잠정 채택(수정 추후) · 4-5 완료 · D-025 디자인 보류 · 4-6 완료 · 4-7 완료, 보고·승인 대기** · 전제: D-018(섹션 분리 + 가벼운 서버), D-019(발견 섹션 코사인 + Recency), D-011(공개 데모 = 합성 데이터)
> 범위: 배포 전 **React 프로토타입**. FastAPI 연결·배포는 Phase 5–6. Phase 3 잔여 작업(C4, 오류 분석, 동결·Test, 2단계 스파이크)은 병행·미완료 유지.

## 0. 핵심 원칙
1. **데이터셋 분리:** 공개 가능한 것은 합성 데이터(`synthetic`)로 만든 아티팩트뿐. 실데이터(`instacart`) 아티팩트는 로컬 전용이며 프론트엔드 빌드에 들어갈 수 없다 (빌드 검사로 차단).
2. **같은 코드, 다른 데이터:** 합성 데이터에도 `src/ynb`의 같은 모델·평가 코드를 실행한다.
3. **출처 표시:** 모든 추천 카드에 `LIVE` / `PRECOMPUTED` / `BROWSER` 배지 + 화면 상단에 데이터셋 배지 `합성 데이터`.
4. **점수는 추천 점수:** 확률처럼 표시하지 않는다. 추천 이유는 점수 계산에 실제로 쓰인 값으로만 만든다 (M1: 점수 입력값, M2: 기여 이웃, M3-B: TreeSHAP 양의 기여).
5. 프로토타입 단계에서는 서버가 없으므로 `LIVE` 자리는 **같은 export 스크립트가 만든 스냅샷**으로 대체하고 `PRECOMPUTED`로 정직하게 표시한다. 서버 연결(Phase 5) 후 `LIVE`로 바뀐다.

## 1. 출처 배지 정의
| 배지 | 의미 | Phase 4 프로토타입 | Phase 5 이후 |
|---|---|---|---|
| `LIVE` | 서버가 요청 시점에 실제 모델로 계산 | 사용 안 함 (서버 없음) | M1 재구매, M2 발견, M0 |
| `PRECOMPUTED` | 같은 모델로 미리 계산한 결과 (manifest의 model_version 표시) | M1, M2, M3-B, M0 모두 | M3-B (+ 서버 대기 중 대체) |
| `BROWSER` | 브라우저에서 코사인 이웃 표로 계산 | 장바구니 놀이터 | 동일 |
| `합성 데이터` (데이터셋 배지) | 이 화면의 모든 데이터가 합성 데이터 | 항상 표시 | 항상 표시 |

## 2. 단계와 완료 기준 (오너 지정 순서 + 선행 단계)
| # | 단계 | 내용 | 완료 기준 |
|---|---|---|---|
| **4-0 ✅** | 합성 데이터 생성 (D-021) — 2026-11-17 완료 | 생성기 + 문서 + 합성 데이터에서 파이프라인(분할·누출 검사·모델·평가) 실행, 실데이터 접근 감시 | 시드 재현, 누출 검사 통과, `docs/synthetic-data.md` |
| 4-1 ✅ | 모델별 서빙 아티팩트 export — 2026-11-17 완료 (`docs/data-contract.md`) | `scripts/export_serving.py --dataset synthetic`: 데모 고객, 상품, M0 순위, M1·M2·M3-B 추천+이유, 코사인 이웃 표(놀이터), 합성 데이터 평가 지표, 골든 테스트 | 스키마 검증 테스트, 크기 기록 |
| 4-2 ✅ | manifest·모델 버전 — 2026-11-17 완료 (`docs/data-contract.md` 4절) | `manifest.json`, 레코드별 model_version, 공개 게이트 `scripts/publish_check.py` | 모든 추천 레코드에 `model_version`·`source` 포함, 불일치 시 빌드 실패 (테스트 18개) |
| 4-3 ✅ | 와이어프레임 — 승인 (`docs/wireframes.md`, D-022) | Home(소개 + 두 섹션 + 모델 전환·비교), 놀이터, 비교, About — 저충실도 | 오너 승인 |
| 4-4 | 디자인 시스템·상품 카드 — D-023 결정(A70·B30, 세이지), `docs/design-system.md` 초안 + 고화질 메인 시안 — **잠정 채택, 디자인 세부 수정은 추후** | 색·타이포·간격 토큰(라이트/다크), 상품 카드, 출처·데이터셋 배지, 섹션 헤더, 상태(로딩·빈·오류) | 컴포넌트 단위 확인 페이지, 대비 기준 |
| 4-5 | React 화면 구현 — **Home 완성 · 나머지 3개 페이지 뼈대, 결과 보고·승인 대기** (`frontend/`, `docs/build-and-release.md`) | Home, 추천, 놀이터, 비교, About 라우팅·레이아웃 | 스냅샷 데이터로 전 화면 동작 |
| 4-6 ✅ | 모델 전환 — 2026-11-18 완료, 보고·승인 대기 (`/compare`: 같은 고객 나란히 보기·역할·합성 지표·짝지은 차이·다양성) | 재구매 섹션 M1(기본) ↔ M3-B ↔ M0 전환, 결과 전환 애니메이션, 같은 고객 비교 보기 | 전환 시 출처·model_version 표시 유지 |
| 4-7 ✅ | 추천 이유·출처 표시 — 2026-11-18 완료, 보고·승인 대기 (export 독립 재계산 검사 `verify_reasons.py`, 브라우저 검사 `verifyReason.ts`, M2 조사 수정) | 카드별 이유 문장(실제 계산값), 배지, "점수는 확률이 아님" 안내 | 이유-점수 정합성 테스트 (Python export 단계) |
| 4-8 | 장바구니 놀이터 | 상품 검색·담기·빼기, 브라우저 코사인 + Recency 연관 상품, 기여 상품 표시, `BROWSER` 배지 | **Python–JS 골든 테스트 일치** (D-002 7.5) |
| 4-9 | 모바일 반응형 테스트 | 360/390/768/1280 폭, 터치 영역, 가로 스크롤 없음 | Playwright 스크린샷 + 체크리스트 |

## 3. 폴더 구조 (제안)
```
new-basket/
├── src/ynb/
│   ├── synthetic/            # 4-0 합성 데이터 생성기 (실데이터를 읽지 않음)
│   │   ├── catalog.py        #   가상 상품·카테고리·묶음 정의
│   │   └── generate.py       #   고객·주문 생성 → data/synthetic/raw/*.csv (Instacart와 같은 스키마)
│   ├── serving/              # 4-1·4-2
│   │   ├── export.py         #   데이터셋별 아티팩트 생성 (모델 코드 재사용)
│   │   ├── manifest.py       #   model_version, 해시, 검증
│   │   └── schema.py         #   JSON 스키마 (프론트와 공유하는 계약)
│   └── ... (기존 data / features / models / evaluation / recommend)
├── scripts/
│   ├── make_synthetic.py
│   └── export_serving.py     # --dataset synthetic | instacart(로컬 전용)
├── data/
│   ├── raw/                  # 실데이터 (git 제외, 기존)
│   └── synthetic/            # 합성 데이터 (재생성 가능 — git 제외, 생성 스크립트만 추적)
├── artifacts/serving/
│   ├── synthetic/            # 공개 가능 (빌드 시 frontend/public/data로 복사)
│   └── instacart/            # 로컬 전용 — 프론트 빌드에 포함 금지
├── frontend/                 # Vite + React + TypeScript + Tailwind + Motion
│   ├── public/data/          # 빌드 직전 합성 아티팩트 복사본 (git 제외)
│   ├── src/
│   │   ├── app/              #   라우터, 레이아웃, 전역 상태(데이터셋·백엔드 상태)
│   │   ├── pages/            #   Home, Recommend, Playground, Compare, About
│   │   ├── components/       #   ProductCard, SourceBadge, DatasetBadge, SectionHeader,
│   │   │                     #   ModelSwitcher, ReasonList, EmptyState, ErrorState, Skeleton
│   │   ├── design/           #   tokens.css (라이트/다크), 카테고리 SVG 아이콘
│   │   ├── data/             #   snapshot 로더, manifest 검증, 타입(스키마에서 생성)
│   │   └── lib/basketRecs.ts #   브라우저 코사인 + Recency (놀이터)
│   ├── tests/                #   vitest (골든 테스트 포함), Playwright (반응형)
│   └── package.json
├── tests/golden/             # Python이 만든 장바구니 → 기대 추천 (JS·Python 공용)
├── backend/                  # Phase 5 (FastAPI) — 이번 단계 미착수
└── docs/
    ├── phase4-plan.md        # 이 문서
    ├── synthetic-data.md     # 4-0
    ├── data-contract.md      # 4-1 JSON 스키마 설명
    └── design-system.md      # 4-4
```

## 4. 안전장치 (자동 검사)
| 위험 | 장치 |
|---|---|
| 실데이터 아티팩트가 공개 빌드에 섞임 | 프론트 빌드 전 검사: 모든 manifest의 `dataset == "synthetic"`이 아니면 빌드 실패 · `.gitignore`에 `frontend/public/data/`, `artifacts/` 유지 |
| 실제 상품명이 합성 카탈로그에 들어감 | 합성 생성기는 실데이터 파일을 import·read 하지 않음 (테스트: 생성기 모듈이 `data/raw` 경로를 참조하지 않음) |
| 추천 결과와 모델 버전 불일치 | 모든 레코드 `model_version` 필드, 로더가 manifest와 대조 |
| 이유 문장이 계산과 무관 | export 단계에서 이유 생성 = 점수 계산 입력값 (기존 정합성 테스트 재사용) |
| 놀이터 JS 계산이 Python과 다름 | 골든 테스트 (동점 규칙: 점수 내림차순 → product_id 오름차순) |

## 5. 결정 대기 목록 (Phase 4)
| ID | 결정 | 시점 |
|---|---|---|
| **D-021** | 합성 데이터 생성 방식 | **지금** |
| D-022 | 와이어프레임 승인 | 4-3 |
| D-023 | 디자인 방향(색·타이포·카드) | 4-4 |
| D-007 | 데모 기본 모델 표시 정책 (M1 기본, M3-B 비교) — D-018로 사실상 결정, 화면 문구만 확정 | 4-6 |
