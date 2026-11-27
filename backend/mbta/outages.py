"""Read which stations have an elevator or step-free path out of service, from MBTA alerts."""

import time
from datetime import datetime, timezone
from functools import lru_cache
from typing import TypedDict

from backend.mbta.client import FEED_ERRORS, fetch
from backend.planner.timetable import gtfs_stamp, load_stops, read_table

# Seconds before the outages are read again
OUTAGE_TTL = 60.0

# Alerts that can block a step-free path
OUTAGE_EFFECTS = {"ELEVATOR_CLOSURE", "ACCESS_ISSUE"}

# The route key for an entity that names no route, reaching every route
ANY_ROUTE = ""

# How far ahead, in seconds, a trip's outages are read for its own time instead of now
AHEAD_SECONDS = 3600

# Alert moments kept at once: now, plus a few hours ahead
KEPT_MOMENTS = 8


class Outage(TypedDict):
    """One elevator or step-free path out of service at a station."""

    routes: list[str]  # The routes the alert names here, ANY_ROUTE for an entity with none
    headline: str  # The alert's headline ("Back Bay Elevator 854 ... is unavailable.")
    platforms: list[str]  # The platforms the alert names here, empty when it names only the station


@lru_cache(maxsize=1)
def load_station_of(scraped_at: float) -> dict[str, str]:
    """Loads the station every platform, entrance and pathway node belongs to.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        stop_id -> its parent station, for every stop that has one.
    """
    station_of = {}
    for row in read_table("stops.txt"):
        if row["parent_station"]:
            station_of[row["stop_id"]] = row["parent_station"]
    return station_of


@lru_cache(maxsize=KEPT_MOMENTS)
def outages_during(bucket: int, moment: str) -> dict[str, list[Outage]] | None:
    """Fetches the alerts wheelchair users need once per bucket of time, by station.

    Args:
        bucket: The OUTAGE_TTL-wide window.
        moment: "NOW", or the ISO hour a later trip leaves in.

    Returns:
        station id -> its outages, or None when the feed can't be read.
    """
    stamp = gtfs_stamp()
    _, _, parents, _ = load_stops(stamp)
    station_of = load_station_of(stamp)
    params = {"filter[datetime]": moment, "filter[activity]": "USING_WHEELCHAIR"}
    try:
        # 1. Fetch the alerts that affect wheelchair users at that moment
        payload = fetch("/alerts", params)

        outages: dict[str, list[Outage]] = {}
        for alert in payload["data"]:
            attributes = alert["attributes"]

            # 2. Skip alerts that leave a step-free path open
            if attributes["effect"] not in OUTAGE_EFFECTS:
                continue

            # 3. Gather, per station, the routes and the boarding platforms the alert names there
            routes_by_station: dict[str, set[str]] = {}
            platforms_by_station: dict[str, set[str]] = {}
            for entity in attributes["informed_entity"]:
                stop = entity.get("stop")
                if not stop:
                    continue
                station = station_of.get(stop, stop)
                routes_by_station.setdefault(station, set()).add(entity.get("route") or ANY_ROUTE)
                station_platforms = platforms_by_station.setdefault(station, set())
                if stop in parents:
                    station_platforms.add(stop)

            # 4. File the outage under each station
            for station, routes in routes_by_station.items():
                outage = Outage(
                    routes=sorted(routes),
                    headline=attributes["header"].strip(),
                    platforms=sorted(platforms_by_station[station]),
                )
                outages.setdefault(station, []).append(outage)
    except FEED_ERRORS as error:
        print(f"outages: alerts failed: {type(error).__name__}: {error}")
        return None
    return outages


def station_outages(leaves: datetime) -> dict[str, list[Outage]] | None:
    """Reads the stations with an elevator or step-free path out of service when a trip leaves.

    Args:
        leaves: When the trip leaves.

    Returns:
        station id -> its outages, or None when the feed can't be read.
    """
    bucket = int(time.monotonic() // OUTAGE_TTL)
    ahead = (leaves - datetime.now(timezone.utc)).total_seconds()
    if ahead < AHEAD_SECONDS:
        return outages_during(bucket, "NOW")

    # A later trip reads the alerts in effect in the hour it leaves
    hour = leaves.replace(minute=0, second=0, microsecond=0)
    return outages_during(bucket, hour.isoformat())


def headlines_at(
    stop: str, station: str, route: str, outages: dict[str, list[Outage]]
) -> list[str]:
    """Picks the outages that reach a rider on one route at one platform.

    Args:
        stop: The platform or stop the rider uses.
        station: Its station, or the stop itself without one.
        route: The route the rider rides.
        outages: station id -> its outages.

    Returns:
        The headlines that apply. An alert naming platforms reaches riders at those platforms,
        where the elevator is, on any route. One naming only the station reaches its routes.
    """
    headlines: list[str] = []
    for outage in outages.get(station, []):
        if outage["platforms"]:
            is_reached = stop in outage["platforms"]
        else:
            is_reached = route in outage["routes"] or ANY_ROUTE in outage["routes"]
        if is_reached:
            headlines.append(outage["headline"])
    return headlines
