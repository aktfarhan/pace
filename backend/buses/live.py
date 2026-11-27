"""Read the MBTA's live bus times and where its buses are right now."""

import threading
import time
from datetime import datetime
from functools import lru_cache
from typing import TypedDict

import httpx

from backend.mbta.client import fetch

# Seconds before a stop's live times are read again
PREDICTION_TTL = 20.0

# Seconds before a route's buses are found again
VEHICLE_TTL = 15.0

# Live readings kept at once
KEPT_READINGS = 256

# Predictions for buses that won't stop
DROPPED = {"CANCELLED", "SKIPPED"}

# A bus sitting at its stop
STOPPED = "STOPPED_AT"

# What a feed reply can break with: a bad status, a bad body, or a record missing a part
FEED_ERRORS = (httpx.HTTPError, ValueError, KeyError, TypeError)


class Prediction(TypedDict):
    """When one trip will leave a stop."""

    trip: str  # The trip's id
    route: str  # The trip's route id
    sequence: int  # Where the stop falls in the trip, so repeat visits stay apart
    direction: int  # 0 or 1
    headsign: str  # Where the trip is going
    departs: datetime | None  # When it leaves, or None when it won't take riders
    dropped: bool  # Whether the trip was cancelled or skips the stop


class Vehicle(TypedDict):
    """Where one bus is."""

    id: str  # The vehicle's id
    stop: str  # The stop it's at or heading to
    stopped: bool  # Whether it's sitting at that stop
    direction: int  # 0 or 1


# stop -> (the PREDICTION_TTL-wide window it was read in, its live times)
_times: dict[str, tuple[int, list[Prediction] | None]] = {}

# Guards _times across request threads
_times_lock = threading.Lock()


def read_predictions(stops: list[str]) -> dict[str, list[Prediction]] | None:
    """Fetches the live times at several stops in one call.

    Args:
        stops: The stops.

    Returns:
        stop -> one entry per trip, or None when the feed can't be read.
    """
    try:
        payload = fetch("/predictions", {"filter[stop]": ",".join(stops), "include": "trip"})

        # trip_id -> headsign, from the trips sent along
        headsigns = {}
        for record in payload.get("included", []):
            if record["type"] == "trip":
                headsigns[record["id"]] = record["attributes"].get("headsign") or ""

        # Each prediction, filed under its stop
        by_stop: dict[str, list[Prediction]] = {}
        for record in payload["data"]:
            attributes = record["attributes"]
            relations = record["relationships"]
            if attributes.get("direction_id") is None:
                continue
            trip = relations["trip"]["data"]["id"]
            departs = attributes.get("departure_time")
            by_stop.setdefault(relations["stop"]["data"]["id"], []).append(
                Prediction(
                    trip=trip,
                    route=relations["route"]["data"]["id"],
                    sequence=int(attributes.get("stop_sequence") or 0),
                    direction=int(attributes["direction_id"]),
                    headsign=headsigns.get(trip, ""),
                    departs=datetime.fromisoformat(departs) if departs else None,
                    dropped=attributes.get("schedule_relationship") in DROPPED,
                )
            )
    except FEED_ERRORS as error:
        print(f"buses: predictions failed: {type(error).__name__}: {error}")
        return None
    return by_stop


@lru_cache(maxsize=KEPT_READINGS)
def vehicles_during(route: str, bucket: int) -> list[Vehicle] | None:
    """Fetches where a route's buses are once per bucket of time.

    Args:
        route: The route.
        bucket: The VEHICLE_TTL-wide window.

    Returns:
        One entry per bus, or None when the feed can't be read.
    """
    try:
        payload = fetch("/vehicles", {"filter[route]": route})
        vehicles = []
        for record in payload["data"]:
            attributes = record["attributes"]
            stop = (record["relationships"].get("stop") or {}).get("data")

            # Skip a bus that isn't at a stop or running a trip
            if stop is None or attributes.get("direction_id") is None:
                continue
            vehicles.append(
                Vehicle(
                    id=record["id"],
                    stop=stop["id"],
                    stopped=attributes.get("current_status") == STOPPED,
                    direction=int(attributes["direction_id"]),
                )
            )
    except FEED_ERRORS as error:
        print(f"buses: vehicles failed: {type(error).__name__}: {error}")
        return None
    return vehicles


def live_times_at(stops: list[str]) -> dict[str, list[Prediction] | None]:
    """Reads the live times at several stops, fetching the stale ones in one call.

    Args:
        stops: The stops.

    Returns:
        stop -> one entry per trip, or None when the feed can't be read.
    """
    bucket = int(time.monotonic() // PREDICTION_TTL)

    # 1. Find the stops not read in this window
    with _times_lock:
        stale = [stop for stop in dict.fromkeys(stops) if _times.get(stop, (None,))[0] != bucket]

    # 2. Read them all at once, outside the lock
    fresh = read_predictions(stale) if stale else {}

    # 3. Keep the new readings, dropping old windows once there are too many
    with _times_lock:
        for stop in stale:
            _times[stop] = (bucket, None if fresh is None else fresh.get(stop, []))
        if len(_times) > KEPT_READINGS:
            for stop in [stop for stop, (read_in, _) in _times.items() if read_in != bucket]:
                del _times[stop]
        return {stop: _times[stop][1] for stop in stops if stop in _times}


def live_times(stop: str) -> list[Prediction] | None:
    """Reads a stop's live times.

    Args:
        stop: The stop.

    Returns:
        One entry per trip, or None when the feed can't be read.
    """
    return live_times_at([stop]).get(stop)


def live_buses(route: str) -> list[Vehicle] | None:
    """Reads where a route's buses are.

    Args:
        route: The route.

    Returns:
        One entry per bus, or None when the feed can't be read.
    """
    return vehicles_during(route, int(time.monotonic() // VEHICLE_TTL))
