"""Delay measures shared by training the delay model and scoring its calibration."""

from itertools import pairwise

import numpy
import pandas

# How many buckets the calibration error is measured over
BINS = 10

# The words a rider reads, from least to most likely late
RISK_LABELS = ("low", "mid", "high")


def recent_lateness(frame: pandas.DataFrame, window_seconds: int) -> pandas.Series:
    """Reads how late a line was running just before each arrival.

    Args:
        frame: Prepared arrivals, sorted by line and scheduled time.
        window_seconds: How long a window of recent arrivals is.

    Returns:
        The share of those arrivals that ran late, or NaN where the
        window holds nothing.
    """
    window = frame["scheduled_arrival_time"] // window_seconds
    line = ["service_date", "route_id"]

    # Every arrival in the window before this one
    counted = frame.groupby(line + [window])["late"]
    keys = frame.set_index(line + [window]).index
    late = keys.map(counted.sum().groupby(level=[0, 1]).shift(1)).astype("float64")
    seen = keys.map(counted.size().groupby(level=[0, 1]).shift(1)).astype("float64")

    # Less whatever this same trip put into it
    own = frame.groupby(line + ["trip_id", window])["late"].agg(["sum", "size"])
    own = own.groupby(level=[0, 1, 2]).shift(1)
    mine = frame.set_index(line + ["trip_id", window]).index
    late -= mine.map(own["sum"]).astype("float64").fillna(0)
    seen -= mine.map(own["size"]).astype("float64").fillna(0)

    return pandas.Series(
        numpy.where(seen > 0, late / seen, numpy.nan), index=frame.index
    )


def summarize(truth: numpy.ndarray, chance: numpy.ndarray, inside: numpy.ndarray) -> dict:
    """Compares what some of the chances said with what happened to them.

    Args:
        truth: Whether each one ran late.
        chance: The chance each one was given.
        inside: Which ones to look at.

    Returns:
        Their share of everything, the average chance they were given, and how often
        they ran late.
    """
    return {
        "share": inside.mean(),
        "said": chance[inside].mean(),
        "happened": truth[inside].mean(),
    }


def reliability_bins(truth: numpy.ndarray, chance: numpy.ndarray) -> list[dict]:
    """Splits the chance scale into equal buckets and compares each with what happened.

    Args:
        truth: Whether each one ran late.
        chance: The chance each one was given.

    Returns:
        One row per bucket that holds anything: its edges, then its summary.
    """
    edges = numpy.linspace(0, 1, BINS + 1)

    # Each chance's bucket, its high edge included, with a chance of 0 in the first
    bucket = numpy.maximum(numpy.searchsorted(edges, chance) - 1, 0)
    rows = []
    for index, (low, high) in enumerate(pairwise(edges)):
        inside = bucket == index
        if inside.any():
            rows.append({"low": low, "high": high, **summarize(truth, chance, inside)})
    return rows


def calibration_error(truth: numpy.ndarray, chance: numpy.ndarray) -> float:
    """Measures how far the stated chances sit from what happened.

    Args:
        truth: Whether each arrival was late.
        chance: The chance the model gave it.

    Returns:
        The expected calibration error.
    """
    # Each bucket's gap between promise and outcome, weighted by its size
    error = 0.0
    for row in reliability_bins(truth, chance):
        error += row["share"] * abs(row["happened"] - row["said"])
    return error


def risk_labels(chance: numpy.ndarray, cutoffs: tuple[float, float]) -> pandas.Categorical:
    """Names each chance the way an answer does.

    Args:
        chance: Chances of running late.
        cutoffs: Where low ends and high begins.

    Returns:
        "low", "mid" or "high" for each chance.
    """
    low_end, high_start = cutoffs
    edges = [0.0, low_end, high_start, 1.0]
    return pandas.cut(chance, edges, labels=list(RISK_LABELS), include_lowest=True)
