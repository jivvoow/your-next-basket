# Hosting spike 2 — M1 vs M3-B serving cost (Phase 3-11)

Goal: measure what serving M3-B costs compared with M1 on the free host chosen in D-002a (Vercel Hobby),
**without changing the final model and without uploading any real data or real model file**.

## What is deployed
- `app/main.py`: FastAPI app. `MODE` = `m1` or `m3` decides what is imported and loaded.
- The serving **code path is the project's real one** (vendored `src/ynb`: `score_history`, `features_from_history`,
  `ItemCF.top_n`, LightGBM `predict`).
- **Every artifact is DUMMY** (`tools/make_dummy.py`, seed 0): random values with the SHAPES of the final serving set
  (49,688 products, 25,027 × 25,027 conditional item-CF with 100 neighbours/row, product×dow / product×hour share tables,
  LightGBM LambdaRank with 94 trees × 31 leaves on the 26 frozen features, 300 synthetic request users).
  Responses carry `source: "dummy"`. Recommendations are meaningless; only time / memory / size are measured.
- `tools/build.py` assembles `build/m1`, `build/m3` and refuses to build if any file is identical to a file under
  `artifacts/` (real models / serving sets), or is csv/parquet/.env.

## Reproduce
```
python -m venv .venv && .venv/Scripts/python -m pip install fastapi==0.163.1 uvicorn==0.54.0 numpy==2.5.5 pandas==3.1.1 scipy==1.18.1 lightgbm==4.7.0 psutil==7.2.2
.venv/Scripts/python tools/build.py                      # dummy artifacts + build/m1, build/m3
# local
cd build/m3 && ../../.venv/Scripts/python -m uvicorn main:app --port 8103
.venv/Scripts/python tools/measure.py --url http://127.0.0.1:8103 --label local-m3 --warm 100 --conc 1,5,10,20
# Vercel (Hobby, no card): see RESULTS.md for the libgomp note
cd build/m3 && npx vercel link --yes --project ynb-spike2-m3 && npx vercel deploy --prod --yes
.venv/Scripts/python tools/measure.py --url https://ynb-spike2-m3.vercel.app --label vercel-m3-warm --warm 50 --conc 1,5,10,20
```
Results: `results/*.json`, summary in `RESULTS.md`.
