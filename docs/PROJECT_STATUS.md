# SMS Shield Project Status Tracker

> **Project ID:** NLP-04  
> **Last Verified:** 2026-12-01 (`v2.0.0`)  
> **Overall Status:** Data Analytics, Upgraded NLP (`v2.0.0`), Word+Char ML Pipeline, Flask API & Frontend Integration `VERIFIED`

---

## 1. Module Status Matrix

| Component | Location | Status | Notes |
| :--- | :--- | :--- | :--- |
| **Raw UCI Dataset** | `data/raw/SMSSpamCollection` | `VERIFIED` | `5,574` rows (`4,827` ham, `747` spam), `0` nulls, `403` duplicates removed before split. |
| **Supplemental Training Set** | `data/supplemental/modern_sms_supplement.csv` | `VERIFIED` | `100` balanced synthetic modern SMS (`50` ham, `50` spam), disjoint from eval set, added to `X_train` only. |
| **Real-World Eval Set** | `data/evaluation/real_world_sms_eval.csv` | `VERIFIED` | Isolated `40`-message benchmark (`20` ham, `20` spam across 8 categories); never used in training/tuning. |
| **NLP Preprocessing** | `src/nlp/preprocess.py` | `VERIFIED` | Safe URL domain/path preservation (query stripped), OTP vs. `<phone>` separation, `Rs.`/`INR`→`<curr>`, comma numbers→`<num>`, dates→`<date>`, negation retention. |
| **ML Training & Eval** | `src/models/train.py`, `src/models/evaluate.py` | `VERIFIED` | `FeatureUnion(word 1-2 + char_wb 3-5)`; strict `cv_mean_f1` selection; zero test leakage. |
| **Prediction Handover** | `src/predict.py`, `src/models/predict.py` | `VERIFIED` | Loads `models/spam_pipeline.joblib` once; single & vectorized batch inference. |
| **Flask Backend API** | `app.py`, `src/api/routes.py`, `src/api/model_service.py` | `VERIFIED` | `/`, `/api/health`, `/api/predict`, `/api/bulk-predict`, `/api/download/<id>`, `/api/analytics`, `/api/model-info`. |
| **Frontend UI** | `templates/index.html`, `static/css/style.css`, `static/js/app.js` | `VERIFIED` | Lavender Dream UI verified via live browser QA (`1280x800`). |

---

## 2. Verified Evaluation Metrics (`v2.0.0`)

- **UCI Held-out Test Split (`1,035` unique rows):**
  - Accuracy: `0.9874` | Precision (Spam): `0.9609` | Recall (Spam): `0.9389` | F1-Score: `0.9498` (`TN=899, FP=5, FN=8, TP=123`)
- **Isolated 40-Message Real-World Benchmark:**
  - Baseline `v1.0.0`: Accuracy `0.7000`, SPAM Precision `0.6429`, SPAM Recall `0.9000`, SPAM F1 `0.7500` (`TN=10, FP=10, FN=2, TP=18`; `otp=0/5`)
  - Improved `v2.0.0`: Accuracy `0.8750`, SPAM Precision `0.8000`, SPAM Recall `1.0000`, SPAM F1 `0.8889` (`TN=15, FP=5, FN=0, TP=20`; `otp=5/5`, `cashback=5/5`, `phishing=5/5`, `banking_alert=1/5`)
