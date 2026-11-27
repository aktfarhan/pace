"""Read whether a trip works without stairs: the GTFS stops and transfers, plus outages."""

from datetime import datetime
from functools import lru_cache
from itertools import pairwise
from typing import TypedDict

from backend.mbta.outages import headlines_at, station_outages
from backend.planner.fares import Ride
from backend.planner.timetable import gtfs_stamp, load_stops, read_table

# wheelchair_boarding values: no information, step-free, and not step-free
NO_INFO = "0"
STEP_FREE = "1"
NOT_STEP_FREE = "2"

# The wheelchair_transfer value for a transfer that isn't step-free
BLOCKED_TRANSFER = "2"


class Access(TypedDict):
    """Whether a trip works without stairs, and what may get in the way."""

    notes: list[str]  # Stations and transfers that aren't step-free, then outage headlines
    step_free: bool | None  # Whether every stop and transfer is step-free, None when unknown


@lru_cache(maxsize=1)
def load_boarding(scraped_at: float) -> dict[str, str]:
    """Loads each stop's wheelchair_boarding value.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        stop_id -> its value, an empty one read as no information.
    """
    boarding = {}
    for row in read_table("stops.txt"):
        boarding[row["stop_id"]] = row["wheelchair_boarding"] or NO_INFO
    return boarding


@lru_cache(maxsize=1)
def load_blocked_transfers(scraped_at: float) -> set[tuple[str, str]]:
    """Loads the transfers the timetable marks as needing stairs.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        Each (from stop, to stop) whose wheelchair_transfer is BLOCKED_TRANSFER.
    """
    blocked = set()
    for row in read_table("transfers.txt"):
        if row["wheelchair_transfer"] == BLOCKED_TRANSFER:
            blocked.add((row["from_stop_id"], row["to_stop_id"]))
    return blocked


def is_step_free(stop: str, scraped_at: float) -> bool | None:
    """Reads whether a rider can board or leave at a stop without stairs.

    Args:
        stop: The platform or stop id.
        scraped_at: When the tables were scraped.

    Returns:
        True or False, or None when the timetable doesn't say.
    """
    boarding = load_boarding(scraped_at)
    _, _, parents, _ = load_stops(scraped_at)
    value = boarding.get(stop, NO_INFO)

    # A platform with no value of its own takes its station's
    if value == NO_INFO and stop in parents:
        value = boarding.get(parents[stop], NO_INFO)

    # Return True for step-free, False for not, None for no information
    if value == STEP_FREE:
        return True
    if value == NOT_STEP_FREE:
        return False
    return None


def trip_access(rides: list[Ride]) -> Access | None:
    """Reads whether a trip's stops and transfers are step-free, with any outage on the way.

    Args:
        rides: The rides, in order.

    Returns:
        The access, or None for a trip with no rides.
    """
    if not rides:
        return None
    stamp = gtfs_stamp()
    names, _, parents, _ = load_stops(stamp)
    outages = station_outages(datetime.fromisoformat(rides[0]["depart"]))

    # 1. Collect each stop the rider boards or leaves at, with its route, once each, in order
    uses: list[tuple[str, str]] = []
    for ride in rides:
        uses.append((ride["board_stop"], ride["route_id"]))
        uses.append((ride["alight_stop"], ride["route_id"]))
    unique_uses = list(dict.fromkeys(uses))

    # 2. Note each station that isn't step-free, and gather the outages that reach a stop used
    blocked_notes: list[str] = []
    outage_notes: list[str] = []
    has_unknown = outages is None
    for stop, route in unique_uses:
        station = parents.get(stop, stop)
        step_free = is_step_free(stop, stamp)
        if step_free is None:
            has_unknown = True
        if step_free is False:
            blocked_notes.append(f"{names.get(station, station)} isn't step-free")
        outage_notes.extend(headlines_at(stop, station, route, outages or {}))

    # 3. Note each transfer between rides that the timetable marks as needing stairs
    blocked_transfers = load_blocked_transfers(stamp)
    for earlier, later in pairwise(rides):
        if (earlier["alight_stop"], later["board_stop"]) in blocked_transfers:
            station = parents.get(earlier["alight_stop"], earlier["alight_stop"])
            blocked_notes.append(f"The transfer at {names.get(station, station)} isn't step-free")

    # 4. Return the trip as step-free only when every stop and transfer says so
    notes = list(dict.fromkeys(blocked_notes + outage_notes))
    if blocked_notes:
        return Access(notes=notes, step_free=False)
    return Access(notes=notes, step_free=None if has_unknown else True)
