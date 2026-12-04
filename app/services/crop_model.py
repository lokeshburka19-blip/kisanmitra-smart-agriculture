import joblib
import json
import numpy as np
import pandas as pd
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
import logging
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class CropModelService:
    def __init__(self):
        self.settings = get_settings()
        self.model = None
        self.scaler = None
        self.nn = None
        self.meta = None
        self.FEATURES = None
        self.RANGES = None
        self._load_model()

    def _load_model(self):
        try:
            model_path = self.settings.CROP_MODEL_PATH
            meta_path = self.settings.CROP_META_PATH

            if not model_path.exists() or not meta_path.exists():
                logger.warning(f"Model files not found at {model_path} or {meta_path}. Cannot load model.")
                # Do NOT call _train_model() here - that would overwrite if model exists but path is missing
                return

            art = joblib.load(model_path)
            self.model = art["model"]
            self.scaler = art["scaler"]
            self.nn = art["nn"]

            self.meta = json.load(open(meta_path))
            self.FEATURES = self.meta["features"]
            self.RANGES = self.meta["ranges"]
            logger.info(f"Loaded model: {self.meta['model']}")

        except Exception as e:
            logger.error(f"Error loading model: {e}")
            # Do NOT call _train_model() here - preserve the existing model state
            # If model is None, that's expected - caller should handle gracefully

    def _train_model(self):
        from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
        from sklearn.inspection import permutation_importance
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import cross_val_score, train_test_split
        from sklearn.neighbors import KNeighborsClassifier, NearestNeighbors
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.svm import SVC

        CSV = self.settings.CROP_DATA_PATH
        if not CSV.exists():
            logger.error(f"Training data not found at {CSV}")
            raise FileNotFoundError(f"Training data not found at {CSV}")

        FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
        df = pd.read_csv(CSV)
        X, y = df[FEATURES], df["label"]
        X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)

        models = {
            "LogisticRegression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000)),
            "KNN": make_pipeline(StandardScaler(), KNeighborsClassifier(5)),
            "SVM": make_pipeline(StandardScaler(), SVC(probability=True, random_state=42)),
            "RandomForest": RandomForestClassifier(300, random_state=42),
            "GradientBoosting": GradientBoostingClassifier(random_state=42),
        }
        scores = {}
        for name, m in models.items():
            cv = cross_val_score(m, X_tr, y_tr, cv=5).mean()
            m.fit(X_tr, y_tr)
            scores[name] = {"cv_acc": round(float(cv), 4), "test_acc": round(float(m.score(X_te, y_te)), 4)}

        best_name = max(scores, key=lambda k: scores[k]["cv_acc"])
        best = models[best_name]

        imp = permutation_importance(best, X_te, y_te, n_repeats=10, random_state=42)
        importance = sorted(
            ([f, round(float(v), 4)] for f, v in zip(FEATURES, imp.importances_mean)),
            key=lambda t: -t[1]
        )

        base = best.predict(X_te)
        rng = np.random.default_rng(0)
        robust = {}
        for pct in (0.05, 0.10, 0.20):
            robust[f"{int(pct*100)}%"] = {}
            for f in FEATURES:
                fl = []
                for _ in range(15):
                    Xp = X_te.copy()
                    Xp[f] = Xp[f] * (1 + rng.uniform(-pct, pct, len(Xp)))
                    fl.append((best.predict(Xp) != base).mean())
                robust[f"{int(pct*100)}%"][f] = round(float(np.mean(fl)), 4)

        sc = StandardScaler().fit(X_tr)
        nn = NearestNeighbors(n_neighbors=6).fit(sc.transform(X_tr))
        d = nn.kneighbors(sc.transform(X_tr))[0][:, 1:].mean(axis=1)

        meta = {
            "model": best_name,
            "features": FEATURES,
            "scores": scores,
            "importance": importance,
            "robustness": robust,
            "support_threshold": float(np.percentile(d, 95)),
            "ranges": {f: [float(df[f].min()), float(df[f].max())] for f in FEATURES}
        }

        self.settings.MODEL_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump({"model": best, "scaler": sc, "nn": nn}, self.settings.CROP_MODEL_PATH)
        json.dump(meta, open(self.settings.CROP_META_PATH, "w"), indent=1)

        self.model = best
        self.scaler = sc
        self.nn = nn
        self.meta = meta
        self.FEATURES = FEATURES
        self.RANGES = meta["ranges"]
        logger.info(f"Trained and saved new model: {best_name}")

    def ranked(self, row: Dict[str, float]) -> Tuple[np.ndarray, np.ndarray]:
        df_row = pd.DataFrame([row])[self.FEATURES]
        p = self.model.predict_proba(df_row)[0]
        o = np.argsort(p)[::-1]
        return self.model.classes_[o], p[o]

    def predict(self, inp: Dict[str, float]) -> Dict[str, Any]:
        row = inp
        classes, proba = self.ranked(row)
        top, conf, margin = classes[0], float(proba[0]), float(proba[0] - proba[1])

        warnings = []
        for f, v in row.items():
            lo, hi = self.RANGES[f]
            if v < lo or v > hi:
                warnings.append(f"{f}={v} is outside the training range [{lo:.1f}, {hi:.1f}]")

        dist = float(self.nn.kneighbors(self.scaler.transform(pd.DataFrame([row])[self.FEATURES]))[0].mean())
        if dist > self.meta["support_threshold"]:
            warnings.append("Poorly supported: few similar samples in training data")

        if conf < 0.6:
            warnings.append(f"Low confidence ({conf:.0%})")
        if margin < 0.2:
            warnings.append(f"Top-2 crops are close: {classes[0]} vs {classes[1]}")

        rng = np.random.default_rng(0)
        changed = sum(
            self.ranked({f: v * (1 + rng.uniform(-0.1, 0.1)) for f, v in row.items()})[0][0] != top
            for _ in range(40)
        )
        stability = 1 - changed / 40
        if stability < 0.8:
            warnings.append(f"Unstable: prediction changed in {changed}/40 perturbed runs")

        importance_dict = dict(self.meta["importance"])

        return {
            "recommended_crop": top,
            "confidence": round(conf, 3),
            "stability": round(stability, 2),
            "reliable": not warnings,
            "warnings": warnings,
            "top3": [{"crop": c, "probability": round(float(p), 3)} for c, p in zip(classes[:3], proba[:3])],
            "feature_importance": importance_dict
        }

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "model": self.meta["model"],
            "scores": self.meta["scores"],
            "feature_importance": self.meta["importance"],
            "robustness_flip_rate": self.meta["robustness"]
        }

    def predict_with_scenario(self, row: Dict[str, float], temp_change: float = 0,
                              rainfall_change_pct: float = 0, humidity_change: float = 0) -> Dict[str, Any]:
        modified_row = row.copy()
        modified_row["temperature"] += temp_change
        modified_row["rainfall"] *= (1 + rainfall_change_pct / 100)
        modified_row["humidity"] += humidity_change
        modified_row["humidity"] = max(0, min(100, modified_row["humidity"]))
        return self.predict(modified_row)


crop_model_service = CropModelService()