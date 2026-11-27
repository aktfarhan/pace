"""Train the delay model on the prepared LAMP arrivals."""

from datetime import date, timedelta
from pathlib import Path

import joblib
import pandas
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss, roc_auc_score

from models.delay_measures import calibration_error, recent_lateness, risk_labels

ROOT = Path(__file__).resolve().parent.parent
IN_FILE = ROOT / "data" / "raw" / "lamp_delays.parquet"
OUT_FILE = ROOT / "models" / "artifacts" / "delay.pkl"

# The last four weeks are held out and never trained on
HELD_OUT_DAYS = 28

# A train counts as late past this many minutes
LATE_MINUTES = 5

# The window a line's recent lateness is read over
WINDOW_SECONDS = 900

# How many arrivals to fit on
SAMPLE = 2_000_000

# What the model reads
FEATURES = ["recent", "stop_rate", "route_id"]

# Where low ends and high begins
CUTOFFS = (0.2, 0.5)


print(f"Training on {IN_FILE}")
arrivals = pandas.read_parquet(
    IN_FILE,
    columns=[
        "service_date",
        "route_id",
        "trip_id",
        "stop_id",
        "scheduled_arrival_time",
        "delay_minutes",
    ],
)
arrivals["late"] = (arrivals["delay_minutes"] > LATE_MINUTES).astype("int8")
arrivals = arrivals.sort_values(["service_date", "route_id", "scheduled_arrival_time"])
arrivals["recent"] = recent_lateness(arrivals, WINDOW_SECONDS)
arrivals["route_id"] = arrivals["route_id"].astype("category")

# The split runs on time
last = date.fromisoformat(str(arrivals["service_date"].max()))
cutoff = int((last - timedelta(days=HELD_OUT_DAYS - 1)).strftime("%Y%m%d"))
earlier = arrivals[arrivals["service_date"] < cutoff]
held_out = arrivals[arrivals["service_date"] >= cutoff].copy()

print(f"  train {len(earlier):,} arrivals before {cutoff}")
print(
    f"  test  {len(held_out):,} arrivals from {cutoff} to {arrivals['service_date'].max()}"
)

# A stop's own record, read only from the training window
stop_rate = earlier.groupby("stop_id")["late"].mean()
prior = float(earlier["late"].mean())

# What each side is fitted and judged on
fitting = earlier.sample(n=min(SAMPLE, len(earlier)), random_state=0).copy()
fitting["stop_rate"] = fitting["stop_id"].map(stop_rate).fillna(prior)
held_out["stop_rate"] = held_out["stop_id"].map(stop_rate).fillna(prior)
fitting = fitting.dropna(subset=FEATURES)
held_out = held_out.dropna(subset=FEATURES)

model = HistGradientBoostingClassifier(
    max_iter=250,
    learning_rate=0.07,
    categorical_features=["route_id"],
    random_state=0,
)
print(f"  fitting on {len(fitting):,} of them")
model.fit(fitting[FEATURES], fitting["late"])

# Scored on the weeks the model never saw
chance = model.predict_proba(held_out[FEATURES])[:, 1]
truth = held_out["late"].to_numpy()
scores = {
    "auc": float(roc_auc_score(truth, chance)),
    "brier": float(brier_score_loss(truth, chance)),
    "ece": float(calibration_error(truth, chance)),
}
print(f"\nHeld out {len(held_out):,} arrivals")
print(
    f"  AUC {scores['auc']:.4f}   Brier {scores['brier']:.4f}   ECE {scores['ece']:.4f}"
)

# The three words a user reads
labels = risk_labels(chance, CUTOFFS)
print("\n  label  share   actually late")
for name, group in held_out.groupby(labels, observed=True):
    print(
        f"  {name:<6} {len(group) / len(held_out):>5.1%}   {group['late'].mean():>10.1%}"
    )

# Everything serving needs to repeat a prediction
OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
half_written = OUT_FILE.with_suffix(".part.pkl")
joblib.dump(
    {
        "model": model,
        "stop_rate": stop_rate.to_dict(),
        "prior": prior,
        "features": FEATURES,
        "cutoffs": CUTOFFS,
        "late_minutes": LATE_MINUTES,
        "window_seconds": WINDOW_SECONDS,
        "routes": list(arrivals["route_id"].cat.categories),
        "held_out_from": int(cutoff),
        "scores": scores,
    },
    half_written,
)

# An interrupted dump must not land under the name serving reads
half_written.replace(OUT_FILE)
print(f"\nSaved {OUT_FILE} ({OUT_FILE.stat().st_size / 1e6:.1f} MB)")
