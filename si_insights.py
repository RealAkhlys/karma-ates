"""SI-powered insights engine: sustain/extinguish model, scaling numbers,
cool-flame detection and an evidence-retrieval assistant.

Every output is derived from the experiment table it is given. When the table is
too small for an honest answer the engine says so instead of guessing.
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import LeaveOneOut, cross_val_score
from sklearn.pipeline import Pipeline

from flame_core import (
    CONCURRENT, EXTINGUISHED, SUSTAINED, UNKNOWN, cool_flame_mask,
    harmonize_frame, sample_dataset,
)

FEATURES = ["O2_pct", "Pressure_kPa", "Airflow_cms", "Thickness_mm", "Concurrent_Flow"]
MIN_TRAIN_ROWS = 6          # below this no model is fitted
LOW_CONFIDENCE_ROWS = 30    # below this results are flagged as low confidence
MIN_EVIDENCE_SCORE = 0.08   # TF-IDF cosine similarity below which we report "no close match"


def _feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    X = df[["O2_pct", "Pressure_kPa", "Airflow_cms", "Thickness_mm"]].copy()
    X["Concurrent_Flow"] = (df["Flow_Direction"] == CONCURRENT).astype(float)
    return X[FEATURES]


class InsightsEngine:
    def __init__(self, df: pd.DataFrame):
        self.df = df.reset_index(drop=True)
        self.model = None
        self.n_train = 0
        self.cv_accuracy = None
        self._train()
        self._build_index()

    # ------------------------------------------------------------------ #
    # 1. Sustain / extinguish model
    # ------------------------------------------------------------------ #
    def _train(self):
        known = self.df[self.df["Outcome"].isin([SUSTAINED, EXTINGUISHED])]
        self.n_train = len(known)
        y = (known["Outcome"] == SUSTAINED).astype(int)
        if self.n_train < MIN_TRAIN_ROWS or y.nunique() < 2:
            return  # one class or too few rows: any "probability" would be fiction
        X = _feature_frame(known)
        self.model = Pipeline([
            ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("forest", RandomForestClassifier(n_estimators=200, random_state=42)),
        ]).fit(X, y)
        if self.n_train <= 60:
            try:
                scores = cross_val_score(
                    Pipeline([
                        ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
                        ("forest", RandomForestClassifier(n_estimators=50, random_state=42)),
                    ]), X, y, cv=LeaveOneOut())
                self.cv_accuracy = float(scores.mean() * 100)
            except ValueError:
                self.cv_accuracy = None

    def predict(self, o2_pct, pressure_kpa, airflow_cms, thickness_mm=2.0, concurrent=True) -> dict:
        """Estimate whether a fire sustains in the given cabin conditions."""
        info = {"n_train": self.n_train, "cv_accuracy": self.cv_accuracy,
                "low_confidence": self.n_train < LOW_CONFIDENCE_ROWS}
        if self.model is None:
            return {**info, "prob_sustained": None,
                    "message": f"Not enough labelled experiments to estimate ({self.n_train} usable, "
                               f"{MIN_TRAIN_ROWS} needed with both outcomes present)."}
        row = pd.DataFrame([[o2_pct, pressure_kpa, airflow_cms, thickness_mm, float(bool(concurrent))]],
                           columns=FEATURES)
        prob = float(self.model.predict_proba(row)[0][list(self.model.classes_).index(1)] * 100)
        return {**info, "prob_sustained": prob,
                "verdict": "Fire sustains itself" if prob > 50 else "Fire self-extinguishes"}

    # ------------------------------------------------------------------ #
    # 2. Dimensionless scaling (simplified)
    # ------------------------------------------------------------------ #
    @staticmethod
    def scaling_numbers(airflow_cms: float, length_m: float = 0.1, temp_k: float = 1100.0) -> dict:
        """Reynolds and Damkohler numbers for a lab-to-cabin scaling sanity check.

        Simplified: air viscosity follows a T^1.7 power law and chemistry is a single
        Arrhenius time (tau = 0.05 * exp(3000 / T) s). Use for relative comparison only.
        """
        v = max(airflow_cms, 0.0) / 100.0
        length_m = max(length_m, 1e-3)
        temp_k = max(temp_k, 300.0)
        nu = 1.5e-5 * (temp_k / 300.0) ** 1.7
        re = v * length_m / nu
        tau_flow = length_m / max(v, 1e-3)
        tau_chem = 0.05 * np.exp(3000.0 / temp_k)
        da = tau_flow / tau_chem
        return {
            "reynolds": float(round(re, 1)),
            "damkohler": float(round(da, 2)),
            "regime": "Laminar" if re < 2300 else "Turbulent",
            "stability": "Stable flame (Da > 1)" if da > 1 else "Near blow-off (Da < 1)",
        }

    # ------------------------------------------------------------------ #
    # 3. Cool-flame detector
    # ------------------------------------------------------------------ #
    def cool_flames(self) -> pd.DataFrame:
        mask = cool_flame_mask(self.df)
        return self.df[mask][["Experiment_ID", "Fuel", "Max_Temp_K", "Droplet_Delta", "Notes"]]

    # ------------------------------------------------------------------ #
    # 4. Evidence retrieval ("what-if" assistant)
    # ------------------------------------------------------------------ #
    def _build_index(self):
        self.docs = [
            f"[{r.Experiment_ID} | {r.Source}] {r.Fuel} ({r.Fuel_Phase}, "
            f"{'' if pd.isna(r.Thickness_mm) else f'{r.Thickness_mm:g} mm, '}{r.Flow_Direction} flow). "
            f"Conditions: {r.O2_pct:g}% O2, {r.Pressure_kPa:g} kPa, {r.Airflow_cms:g} cm/s. "
            f"Outcome: {r.Outcome}. {r.Notes}"
            if not (pd.isna(r.O2_pct) or pd.isna(r.Pressure_kPa) or pd.isna(r.Airflow_cms)) else
            f"[{r.Experiment_ID} | {r.Source}] {r.Fuel} ({r.Fuel_Phase}). Outcome: {r.Outcome}. {r.Notes}"
            for r in self.df.itertuples()
        ]
        self.vectorizer = self.doc_vectors = None
        if self.docs:
            self.vectorizer = TfidfVectorizer(stop_words="english")
            self.doc_vectors = self.vectorizer.fit_transform(self.docs)

    def ask(self, question: str, k: int = 3) -> dict:
        """Return the closest experiments and a summary built only from them."""
        empty = {"question": question, "evidence": [], "confidence": 0.0, "answer": None}
        if not self.docs or not question.strip():
            return empty
        sims = cosine_similarity(self.vectorizer.transform([question]), self.doc_vectors).ravel()
        order = [i for i in sims.argsort()[::-1][:k] if sims[i] >= MIN_EVIDENCE_SCORE]
        if not order:
            return empty
        rows = self.df.iloc[order]
        evidence = [{"text": self.docs[i], "score": float(sims[i] * 100), "index": int(i)} for i in order]
        return {"question": question, "evidence": evidence,
                "confidence": float(sims[order[0]] * 100), "answer": self._summarise(rows)}

    @staticmethod
    def _summarise(rows: pd.DataFrame) -> str:
        sustained = rows[rows["Outcome"] == SUSTAINED]
        out = rows[rows["Outcome"] == EXTINGUISHED]
        n = len(rows)
        parts = [f"Among the {n} closest experiment{'s' if n != 1 else ''}, {len(sustained)} sustained "
                 f"burning and {len(out)} self-extinguished."]
        if len(sustained) and sustained["Airflow_cms"].notna().any():
            lo = sustained.loc[sustained["Airflow_cms"].idxmin()]
            parts.append(f"The lowest airflow that still sustained a flame was {lo.Airflow_cms:g} cm/s ({lo.Fuel}).")
        if len(out) and out["Airflow_cms"].notna().any():
            hi = out.loc[out["Airflow_cms"].idxmax()]
            parts.append(f"The highest airflow at which a flame went out was {hi.Airflow_cms:g} cm/s ({hi.Fuel}).")
        cool = rows[cool_flame_mask(rows)]
        if len(cool):
            parts.append("Hidden cool-flame burning was recorded for " + ", ".join(cool["Fuel"]) +
                         ": the visible flame ended while the fuel kept reacting.")
        return " ".join(parts)


if __name__ == "__main__":
    path = "master_combustion_dataset.csv"
    if os.path.exists(path):
        data, _ = harmonize_frame(pd.read_csv(path), source=path)
    else:
        print("No master dataset found - using illustrative sample rows.\n")
        data = sample_dataset()
    engine = InsightsEngine(data)
    print("1. Mars habitat estimate:", engine.predict(26.0, 70.0, 4.0))
    print("2. Scaling:", engine.scaling_numbers(20.0, 0.5, 1320))
    print("3. Cool flames:\n", engine.cool_flames())
    print("4. What-if:", engine.ask("If we turn off the ventilation fan, does PMMA plastic go out?"))