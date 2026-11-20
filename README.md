# Your Next Basket

**고객의 과거 구매 이력을 분석해 다음 장바구니에 담길 상품을 추천하는 개인화 추천 서비스입니다.**

데이터 분석부터 추천 모델 설계·평가, React 프론트엔드, FastAPI 서버 구축 및 배포까지 프로젝트 전 과정을 직접 진행했습니다.

- **Live Demo:** https://your-next-basket.vercel.app
- **API Server:** https://your-next-basket-api.vercel.app/api/health (Seoul Region)

> 모델 개발과 최종 평가는 Kaggle Instacart 데이터셋으로 진행했습니다. 공개 데모는 규칙 기반으로 생성한 합성 데이터만 사용하며, 원본 데이터와 실데이터 모델 파일은 공개하지 않습니다.

---

## 1. Overview

| Page | Description |
|---|---|
| **Home** (`/`) | 고객별 재구매 상품 Top 10 및 신규 상품 추천 |
| **Playground** (`/playground`) | 장바구니에 상품을 담고 연관 상품 추천 체험 |
| **Compare** (`/compare`) | 동일 고객을 대상으로 추천 모델별 결과 비교 |
| **About** (`/about`) | 데이터 구성, 모델 및 평가 방법 확인 |

### Key Features

- 고객 구매 이력 기반 개인화 추천
- 추천 상품별 근거 및 모델별 순위 변화 제공
- 실시간 추천 서버와 사전 계산 결과의 하이브리드 구조
- 고객별 추천 결과 및 모델 평가 지표 시각화

## 2. Models & Evaluation

### Recommendation Models

| Model | Method | Purpose |
|---|---|---|
| **M0** | 인기 상품 기반 | 전체 판매 순위 기준선 |
| **M1** | 구매 습관 기반 | 구매 빈도와 최근성을 반영한 재구매 추천 |
| **M2** | 함께 구매하는 상품 | 상품 간 코사인 유사도 + 최근성 가중 기반 신규 상품 발견 |
| **M3-B** | 구매 패턴 AI | 후보 생성 후 LightGBM LambdaRank로 추천 순위 재정렬 |

### Instacart Test Results (Final)

<sub>Test · 13,091 customers · 설정 동결 후 1회 평가 · Mean [95% Bootstrap CI]</sub>

| Model | NDCG@10 | Recall@10 | Hit@10 |
|---|---:|---:|---:|
| **M3-B 구매 패턴 AI** | **0.435** [0.430–0.440] | 0.360 [0.356–0.365] | 87.2% |
| M1 구매 습관 기반 | 0.421 [0.416–0.426] | 0.350 [0.345–0.355] | 85.9% |
| M0 인기 상품 기반 | 0.097 [0.095–0.100] | 0.069 [0.067–0.071] | 45.8% |

**Key Findings**

- 개인화 추천(M1)은 인기순(M0)보다 NDCG@10 기준 약 4.3배 높았습니다. 같은 고객끼리 비교한 차이는 +0.323 [0.319–0.328]입니다.
- M3-B는 M1보다 NDCG@10 +0.014 [0.013–0.016](약 3.4%) 높았고, 차이는 통계적으로 분명했습니다. 하지만 요청당 지연이 약 9배(로컬 p50 10.8ms → 92.5ms), 메모리가 약 2배였고, 추천 이유의 약 95%가 M1 점수로 설명됐습니다. 그래서 작은 정확도 이득보다 비용·설명 가능성을 우선해 **M1을 기본 추천**으로, M3-B는 비교용으로 제공합니다.
- 신규 상품은 정답의 약 80%가 후보 단계에서 빠졌습니다(검증 세트 오류 분석). 순위보다 후보 생성이 병목이라는 뜻이라, 재구매와 신규 발견을 별도 섹션으로 나눴습니다.

<sub>NDCG@10은 추천 순위의 품질, Recall@10은 실제 구매 상품이 상위 10개에 포함된 비율, Hit@10은 상위 10개 안에 정답이 하나라도 있는 고객 비율입니다. 정답 장바구니가 10개를 넘는 고객이 있어 Recall@10의 최대값은 약 0.85입니다.</sub>

### Synthetic Data Evaluation (Public Demo)

<sub>Validation · 211 customers · Mean [95% Bootstrap CI]</sub>

| Model | NDCG@10 | Recall@10 |
|---|---:|---:|
| M1 구매 습관 기반 | 0.380 [0.351–0.412] | 0.324 [0.294–0.352] |
| M3-B 구매 패턴 AI | 0.376 [0.348–0.407] | 0.331 [0.302–0.359] |
| M0 인기 상품 기반 | 0.147 [0.127–0.167] | 0.127 [0.110–0.147] |

- 데모 화면의 수치입니다. 개인화 추천은 인기순보다 약 2.6배 높았습니다.
- 합성 데이터에서는 M3-B와 M1의 차이가 뚜렷하지 않았습니다. 생성 규칙의 재구매 방식이 M1과 같은 형태이고 평가 고객이 211명뿐이기 때문으로, 실제 성능을 의미하지 않습니다.

## 3. Key Highlights

### Data-Driven Modeling

- 고객 단위 Train / Validation / Test 분리
- 고객별 마지막 주문을 예측 대상으로 설정
- 미래 정보 누출 방지 검사
- Paired Bootstrap 기반 모델 성능 비교
- 최종 설정 동결 후 Test 1회 평가

### Explainable Recommendations

- M1: 구매 횟수 및 최근성 기반 추천 이유
- M3-B: TreeSHAP 기반 주요 기여 요인
- M2: 상품 간 유사도 및 추천 기여 상품
- 추천 점수와 실제 구매 확률의 차이 명시

### Real-Time Serving

| Model | Serving |
|---|---|
| M0 / M1 / M2 | FastAPI 실시간 계산 (LIVE) |
| M3-B | 사전 계산 결과 (PRECOMPUTED) |
| Playground | 브라우저에서 직접 계산 (BROWSER) |

- 사전 계산 결과를 먼저 표시하고 서버 응답 검증 후 교체
- 서버 오류 및 시간 초과 시 기존 결과 유지
- SHA-256 해시 및 모델 버전 검증

### Data Privacy & Security

- 원본 데이터·고객별 이력·실데이터 모델 파일은 공개 환경에 미포함
- 독립적인 합성 데이터 생성기 구현
- 빌드 및 배포 단계의 공개 데이터 검증 게이트 구축
- 허용되지 않은 파일 및 비밀 정보 발견 시 배포 차단

### Deployment & Performance

- Vercel Hobby 무료 플랜 활용
- 프론트엔드와 FastAPI 서버 분리 배포
- API 서버는 서울 리전(icn1) 사용

| Metric | Result |
|---|---:|
| Warm Response p50 | 약 120ms |
| Warm Response p95 | 약 190ms |
| Server Computation | 약 48ms |
| Cold Start | 약 4.2초 |

<sub>한국에서 측정, 요청마다 새 연결(첫 방문과 같은 조건).</sub>

## 4. System Architecture

```text
[Python Pipeline]
       │
       ├── Data Processing
       ├── Model Training (M0, M1, M2, M3-B)
       ├── Evaluation
       └── Serving Data Export
                 │
          ┌──────┴──────┐
          ▼             ▼
    [React + Vite]  [FastAPI]
          │             │
     Static Site    Serverless Function
     (Vercel CDN)   (Vercel, Seoul icn1)
```

## 5. Tech Stack

| Category | Technologies |
|---|---|
| Data Processing | Python, pandas, SciPy |
| Machine Learning | LightGBM, LambdaRank, TreeSHAP |
| Backend | FastAPI, Uvicorn |
| Frontend | React, TypeScript, Vite |
| Styling | Tailwind CSS v4 |
| Animation | Motion |
| Routing | React Router |
| Testing | pytest, Vitest, Playwright |
| Deployment | Vercel |

## 6. Testing

| Test | Result |
|---|---:|
| Python pytest | 191 |
| Vitest | 193 |
| Playwright E2E | 63 |
| Live Server E2E | 10 |

- Desktop 1440px / Mobile 375px 반응형 검증
- 추천 결과 및 데이터 정합성 테스트
- 서버 오류 및 응답 검증 테스트
- 키보드 조작 및 접근성 테스트

## 7. Getting Started

**Requirements:** Python 3.12+, Node.js 24

```bash
# 1. Python environment (macOS/Linux: .venv/bin/python)
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-lock.txt
.venv/Scripts/python -m pip install -e .

# 2. Generate synthetic data, train, evaluate and export
.venv/Scripts/python -u scripts/run_synthetic_pipeline.py
.venv/Scripts/python -u scripts/export_serving.py --dataset synthetic

# 3. Frontend
cd frontend
npm ci
npm run dev
```

Local URL: http://localhost:5173

**Optional: Run API Server** (inside `frontend/`)

```bash
npm run api                                       # http://127.0.0.1:8000
VITE_API_URL=http://127.0.0.1:8000 npm run dev    # 화면이 이 서버의 실시간 추천을 사용
```

## 8. Project Structure

| Directory | Description |
|---|---|
| `src/ynb/` | Data processing, features, models, evaluation, synthetic data, serving |
| `scripts/` | Pipeline, experiments, export, validation |
| `server/` | FastAPI server and deployment tools |
| `frontend/` | React application and tests |
| `tests/` | Python tests |
| `configs/` | Model and experiment configurations |
| `docs/` | Architecture and experiment documentation |
| `data/`, `reports/`, `artifacts/` | Local-only data and experiment outputs (Git excluded) |

## 9. Documentation

- [Decision Log](docs/decision-log.md)
- [Experiment Log](docs/experiment-log.md)
- [Models](docs/models.md) · [Features](docs/features.md) · [Metrics](docs/metrics.md)
- [Synthetic Data](docs/synthetic-data.md)
- [Data Contract](docs/data-contract.md)
- [Design System](docs/design-system.md)
- [Build & Release](docs/build-and-release.md)
- [Server README](server/README.md)
- [Hosting Results](server/results/ICN1-RESULTS.md)

## 10. Limitations & Future Work

- **Synthetic Data:** 실제 구매 행동의 계절성, 가격, 품절, 프로모션 등을 반영하지 않습니다.
- **Candidate Generation:** 신규 상품 후보 생성 단계에서 많은 상품을 놓치는 한계가 있습니다.
- **Recommendation Diversity:** 신규 상품 추천의 인기 편향을 개선할 필요가 있습니다.
- **Cold Start:** 서버의 첫 요청에 약 4.2초가 소요됩니다.
- **Future Research:** 재구매 순위 개선, 신규 상품 후보 확장, 고객별 추천 방식 최적화를 검토하고 있습니다.

---

**Your Next Basket**  
*From Data to Personalized Recommendations.*
