# data/

이 폴더의 데이터 파일은 **Git으로 추적하지 않는다** (루트 `.gitignore`: `/data/*`, 이 README만 예외).
원본은 Kaggle *Instacart Market Basket Analysis* 대회에서 각자 규칙 동의 후 내려받는다. 이 저장소는 원본·파생 데이터를 재배포하지 않는다.

## 목표 구조
```
data/
├── raw/         # Kaggle 원본 CSV (수정 금지, 읽기 전용으로 취급)
├── interim/     # 원본을 dtype만 바꿔 Parquet로 변환한 것
└── processed/   # 분할(train/val/test 고객)·피처 등 파이프라인 산출물
```

## 필요한 원본 파일 (6개)
`aisles.csv`, `departments.csv`, `products.csv`, `orders.csv`, `order_products__prior.csv`, `order_products__train.csv`

모든 산출물은 `scripts/`의 스크립트로 원본에서 다시 만들 수 있어야 한다 (수작업 편집 금지).
