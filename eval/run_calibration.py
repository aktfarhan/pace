"""Risk calibration: score the delay model's chances against what really happened."""

import json
import sys
from datetime import datetime, timedelta, timezone
from itertools import permutations
from pathlib import Path

import joblib
import numpy
import pandas
from dotenv import load_dotenv
from sklearn.metrics import brier_score_loss

from backend.core.db import connect
from backend.reliability.lateness import ROUTES, THIN_BUS_WINDOW, THIN_WINDOW, WINDOW_SECONDS
from backend.reliability.risk import ARTIFACT, FAMILY, chance, combined
from models.delay_measures import (
    RISK_LABELS,
    calibration_error,
    recent_lateness,
    reliability_bins,
    risk_labels,
    summarize,
)

# Reads the .env
load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
LAMP_FILE = ROOT / "data" / "raw" / "lamp_delays.parquet"
RUNS_DIR = ROOT / "eval" / "runs"

# One timestamped file per run
run_stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M%S")
output_path = RUNS_DIR / f"calibration-{run_stamp}.jsonl"

# Every part scored has to land under this
TARGET_ECE = 0.10

# The fewest arrivals a live part needs before its score means anything
FEWEST_SCORED = 1_000

# The shortest walk between platforms when changing lines
TRANSFER_SECONDS = 120

# The longest wait for the second line after that walk
WAIT_SECONDS = 780

# How far apart two readings are
QUARTER = timedelta(seconds=WINDOW_SECONDS)

# Every line's quarter hour counts, oldest first
READ_ALL_READINGS = "SELECT route_id, at, late, seen FROM readings ORDER BY route_id, at;"


def held_out_rides(bundle: dict) -> pandas.DataFrame:
    """Scores every held-out arrival the way the model was trained to read it.

    Args:
        bundle: The saved delay model and its lookups.

    Returns:
        One row per arrival, with whether it ran late and the chance the model gave it.
    """
    columns = [
        "service_date",
        "route_id",
        "trip_id",
        "stop_id",
        "parent_station",
        "scheduled_arrival_time",
        "delay_minutes",
    ]
    held_out = [("service_date", ">=", bundle["held_out_from"])]
    rides = pandas.read_parquet(LAMP_FILE, columns=columns, filters=held_out)

    # 1. The features training read, with each stop's record from the training weeks
    rides["late"] = (rides["delay_minutes"] > bundle["late_minutes"]).astype("int8")
    rides = rides.sort_values(["service_date", "route_id", "scheduled_arrival_time"])
    rides["recent"] = recent_lateness(rides, bundle["window_seconds"])
    rides["stop_rate"] = rides["stop_id"].map(bundle["stop_rate"]).fillna(bundle["prior"])
    rides = rides.dropna(subset=bundle["features"]).copy()

    # 2. The model's chance for each
    rides["route_id"] = pandas.Categorical(rides["route_id"], categories=bundle["routes"])
    rides["chance"] = bundle["model"].predict_proba(rides[bundle["features"]])[:, 1]
    return rides


def transfers(rides: pandas.DataFrame) -> pandas.DataFrame:
    """Pairs each ride with the next ride on another line from the same station.

    Args:
        rides: Scored held-out arrivals.

    Returns:
        One row per transfer, with each ride's line, chance and lateness suffixed _1 and _2.
    """
    kept = ["service_date", "parent_station", "scheduled_arrival_time", "route_id"]
    rides = rides.dropna(subset=["parent_station"])[kept + ["late", "chance"]].copy()
    rides["route_id"] = rides["route_id"].astype(str)

    # Green Line branches count as one line
    is_green = rides["route_id"].str.startswith(FAMILY)
    rides["family"] = rides["route_id"].where(~is_green, FAMILY)

    # Each ordered pair of lines, at the stations both serve
    pairs = []
    for first, second in permutations(rides["family"].unique(), 2):
        leaving = rides[rides["family"] == second]
        arriving = rides[rides["family"] == first]
        arriving = arriving[arriving["parent_station"].isin(set(leaving["parent_station"]))]
        if arriving.empty:
            continue

        # The first ride on the second line once the rider has walked over
        ready = arriving.assign(ready=arriving["scheduled_arrival_time"] + TRANSFER_SECONDS)
        joined = pandas.merge_asof(
            ready.sort_values("ready"),
            leaving.sort_values("scheduled_arrival_time"),
            left_on="ready",
            right_on="scheduled_arrival_time",
            by=["service_date", "parent_station"],
            direction="forward",
            tolerance=WAIT_SECONDS,
            suffixes=("_1", "_2"),
        )
        pairs.append(joined.dropna(subset=["chance_2"]))
    return pandas.concat(pairs, ignore_index=True)


def per_arrival(
    quarters: pandas.DataFrame, given: numpy.ndarray
) -> tuple[numpy.ndarray, numpy.ndarray]:
    """Spreads each quarter hour's chance over the next quarter hour's arrivals.

    Args:
        quarters: Quarter hours, with the next one's late and seen counts.
        given: The chance each quarter hour gave.

    Returns:
        Tuple of (whether each next arrival ran late, the chance it was given).
    """
    late = quarters["late_next"].to_numpy()
    on_time = quarters["seen_next"].to_numpy() - late
    truth = numpy.concatenate([numpy.ones(late.sum()), numpy.zeros(on_time.sum())])
    arrival_chance = numpy.concatenate([numpy.repeat(given, late), numpy.repeat(given, on_time)])
    return truth, arrival_chance


def report(
    name: str, truth: numpy.ndarray, given: numpy.ndarray, cutoffs: tuple[float, float]
) -> dict:
    """Prints how well one set of chances matched what happened.

    Args:
        name: What was scored.
        truth: Whether each one ran late.
        given: The chance each one was given.
        cutoffs: Where low ends and high begins.

    Returns:
        The scores, ready to save.
    """
    scores = {
        "part": name,
        "count": len(truth),
        "ece": calibration_error(truth, given),
        "brier": brier_score_loss(truth, given),
        "said": given.mean(),
        "happened": truth.mean(),
        "bins": reliability_bins(truth, given),
        "labels": [],
    }
    print(f"\n{name}: {len(truth):,} scored")
    print(
        f"  ECE {scores['ece']:.4f}   Brier {scores['brier']:.4f}   "
        f"said {scores['said']:.1%}   happened {scores['happened']:.1%}"
    )

    # 1. Each bucket of the chance scale: how much of it there was, what it said, what happened
    print("\n  chance     share    said   happened")
    for row in scores["bins"]:
        print(
            f"  {row['low']:.1f}-{row['high']:.1f}  {row['share']:>7.1%}  {row['said']:>6.1%}  "
            f"{row['happened']:>9.1%}"
        )

    # 2. The three words a rider reads
    print("\n  label      share    said   happened")
    labels = numpy.asarray(risk_labels(given, cutoffs))
    for label in RISK_LABELS:
        inside = labels == label
        if not inside.any():
            continue
        row = {"label": label, **summarize(truth, given, inside)}
        scores["labels"].append(row)
        print(
            f"  {label:<9} {row['share']:>6.1%}  {row['said']:>6.1%}  {row['happened']:>9.1%}"
        )
    return scores


def report_too_few(name: str, quarters: pandas.DataFrame) -> bool:
    """Checks whether a live part has too few arrivals to score, and says so.

    Args:
        name: The part.
        quarters: Its quarter hours, with the next one's seen count.

    Returns:
        Whether the part is left unscored.
    """
    arrivals = int(quarters["seen_next"].sum())
    if arrivals >= FEWEST_SCORED:
        return False
    print(f"\n{name}: only {arrivals:,} arrivals to score, fewer than {FEWEST_SCORED:,}")
    return True


def live_parts(bundle: dict, rides: pandas.DataFrame) -> list[dict]:
    """Scores the chances answers give from live readings against the next quarter hour.

    Args:
        bundle: The saved delay model and its lookups.
        rides: Scored held-out arrivals, for each line's typical stop record.

    Returns:
        The scores of each part that had readings to score.
    """
    with connect() as conn:
        rows = conn.execute(READ_ALL_READINGS).fetchall()
    quarters = pandas.DataFrame(rows, columns=["route_id", "at", "late", "seen"])

    # 1. Each quarter hour next to the one after it
    following = quarters.assign(at=quarters["at"] - QUARTER)
    pairs = quarters.merge(following, on=["route_id", "at"], suffixes=("", "_next"))
    pairs = pairs[pairs["seen_next"] > 0]

    # 2. Only the quarter hours answers would read: past each line's floor, as counts() sets it
    floor = numpy.where(pairs["route_id"].isin(ROUTES), THIN_WINDOW, THIN_BUS_WINDOW)
    counted = pairs[pairs["seen"] >= floor]
    covered = counted["route_id"].isin(bundle["routes"])
    modelled, others = counted[covered], counted[~covered]
    parts = []

    # 3. Lines the model covers: its chance from the live share late and the line's typical stop
    if not report_too_few("Live subway", modelled):
        typical_stop = rides.groupby("route_id", observed=True)["stop_rate"].mean()
        features = pandas.DataFrame(
            {
                "recent": modelled["late"] / modelled["seen"],
                "stop_rate": modelled["route_id"].map(typical_stop),
                "route_id": pandas.Categorical(modelled["route_id"], categories=bundle["routes"]),
            }
        )
        given = bundle["model"].predict_proba(features[bundle["features"]])[:, 1]
        parts.append(report("Live subway", *per_arrival(modelled, given), bundle["cutoffs"]))

    # 4. Other lines fall back to their own counts
    if others.empty:
        print(
            f"\nLive fallback: no quarter hour on other lines reaches {THIN_BUS_WINDOW} "
            "arrivals, so trips on them show no risk"
        )
    elif not report_too_few("Live fallback", others):
        counts = zip(others["late"], others["seen"])
        given = numpy.array([chance(late, seen) for late, seen in counts])
        parts.append(report("Live fallback", *per_arrival(others, given), bundle["cutoffs"]))
    return parts


bundle = joblib.load(ARTIFACT)
rides = held_out_rides(bundle)
first_day, last_day = rides["service_date"].min(), rides["service_date"].max()
print(f"Held-out weeks: {first_day} to {last_day}, never trained on")

# Each ride on its own, as the model was trained to answer
cutoffs = bundle["cutoffs"]
parts = [report("Rides", rides["late"].to_numpy(), rides["chance"].to_numpy(), cutoffs)]

# Trips that change lines: the chance either ride runs late, folded the way answers fold it
trips = transfers(rides)
legs = zip(trips["route_id_1"], trips["route_id_2"], trips["chance_1"], trips["chance_2"])
trip_chance = numpy.array(
    [
        combined([{"route_id": first}, {"route_id": second}], [first_chance, second_chance])
        for first, second, first_chance, second_chance in legs
    ]
)
trip_late = ((trips["late_1"] + trips["late_2"]) > 0).to_numpy(dtype="int8")
trip_name = f"Trips changing lines at {trips['parent_station'].nunique()} stations"
parts.append(report(trip_name, trip_late, trip_chance, cutoffs))

# The live readings answers use, when asked for
if "--readings" in sys.argv:
    parts += live_parts(bundle, rides)

# Save every part's scores
RUNS_DIR.mkdir(exist_ok=True)
with output_path.open("w") as output_file:
    for scores in parts:
        timestamp = datetime.now(timezone.utc).isoformat()
        output_file.write(json.dumps(scores | {"timestamp": timestamp}) + "\n")

passed = all(scores["ece"] < TARGET_ECE for scores in parts)
verdict = "Every part is" if passed else "Not every part is"
print(f"\n{verdict} under the ECE target of {TARGET_ECE}. Saved {output_path}")
sys.exit(0 if passed else 1)
