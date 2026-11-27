"""Work out when the next buses come, from the timetable and the live feed."""

from collections import Counter
from datetime import date, datetime, timedelta
from itertools import pairwise
from statistics import median
from typing import TypedDict
from weakref import WeakKeyDictionary

import numpy as np

from backend.buses.live import Prediction, live_buses, live_times, live_times_at
from backend.buses.routes import (
    UNKNOWN_DIRECTION,
    BusStop,
    Line,
    directions_of,
    lines_of,
    load_bus_stops,
    load_buses,
)
from backend.core.clock import in_boston, moment_at
from backend.planner.days import Day, load_service_day
from backend.planner.timetable import gtfs_stamp, service_date_at, service_seconds

# How late a scheduled bus may be and still count, when the feed sees it
LATE_SECONDS = 15 * 60

# How far either side of now trips are counted for "every N min"
SPACING_BEFORE = 30 * 60
SPACING_AFTER = 90 * 60

# Fewest trips that make a gap worth saying
SPACING_TRIPS = 3

# A bus between two stops sits this far back from the one it's heading to
BETWEEN_STOPS = 0.5

# Where each stop sits in a day's stop list, worked out once per day
_positions: WeakKeyDictionary[Day, dict[str, int]] = WeakKeyDictionary()


class Wait(TypedDict):
    """When the next buses come to one stop on one route."""

    last: str | None  # The clock time of the day's last bus, when the next one is it
    live: bool  # Whether the next time is from the feed
    next: int | None  # Minutes to the next bus, or None when none are left today
    then: int | None  # Minutes to the one after
    first: str | None  # The clock time of tomorrow's first bus, when none are left


class BusSpot(TypedDict):
    """Where one live bus sits along a line."""

    id: str  # The vehicle's id
    spot: float  # Its stop position, halves between stops


class Direction(TypedDict):
    """One way a route runs."""

    toward: str  # Where it goes
    direction: int  # 0 or 1


class RouteStop(TypedDict):
    """One stop on a route's line."""

    code: str  # The number on its sign
    name: str  # Its name
    stop: str  # Its id


class RoutePage(TypedDict):
    """Everything the bus page shows."""

    name: str  # The route's short name ("Harvard - Nubian")
    wait: Wait | None  # The next buses at the rider's stop
    buses: list[BusSpot] | None  # Each bus along the line, or None without the feed
    every: int | None  # Minutes between buses now
    route: str  # The route's id
    stops: list[RouteStop]  # The main pattern's stops, in order
    number: str  # The number on the bus
    others: list[RouteStop]  # Stops only the route's other patterns serve
    running: bool  # Whether buses are out now
    direction: int  # The direction shown
    your_stop: RouteStop | None  # The rider's stop, when this direction serves it
    directions: list[Direction]  # Every direction that runs today or tomorrow
    first_leaves: str | None  # When the next run starts, when none is out


class Departure(TypedDict):
    """One route and direction leaving a stop."""

    wait: Wait  # The next buses
    route: str  # The route's id
    number: str  # The number on the bus
    toward: str  # Where it goes
    direction: int  # 0 or 1


class StopBoard(TypedDict):
    """Everything the stop page shows."""

    code: str  # The number on its sign
    name: str  # Its name
    rows: list[Departure]  # One row per route and direction, soonest first
    stop: str  # Its id
    town: str  # The town it's in


class SavedBus(TypedDict):
    """One saved bus at its stop."""

    stop: str  # The stop's id
    wait: Wait  # The next buses there
    route: str  # The route's id
    number: str  # The number on the bus
    toward: str  # Where it goes
    direction: int  # 0 or 1
    stop_name: str  # The stop's name


class Board(TypedDict):
    """Every saved bus and stop, with their next times."""

    buses: list[SavedBus]  # One per saved bus that still runs
    stops: list[StopBoard]  # One per saved stop that still exists


class Today(TypedDict):
    """The service day running now."""

    day: Day
    now: datetime
    date: date
    stamp: float
    seconds: int


def today(now: datetime) -> Today:
    """Reads the service day running at a moment.

    Args:
        now: The moment.

    Returns:
        The day and the time into it.
    """
    stamp = gtfs_stamp()
    service_date = service_date_at(now)
    return Today(
        day=load_service_day(service_date, stamp),
        now=now,
        date=service_date,
        stamp=stamp,
        seconds=service_seconds(now),
    )


def tomorrow_of(when: Today) -> tuple[date, Day]:
    """Reads the next service day.

    Args:
        when: The service day running now.

    Returns:
        Tuple of (its date, its day).
    """
    following = when["date"] + timedelta(days=1)
    return following, load_service_day(following, when["stamp"])


def clock_of(moment: datetime) -> str:
    """Formats a moment as Boston's clock shows it ("5:16 AM").

    Args:
        moment: The moment.

    Returns:
        The clock time, no leading zero.
    """
    return in_boston(moment).strftime("%I:%M %p").lstrip("0")


def clock_at(service_date: date, seconds: int) -> str:
    """Formats a time on a service day ("5:16 AM").

    Args:
        service_date: The service day.
        seconds: Seconds into it.

    Returns:
        The clock time, no leading zero.
    """
    return clock_of(moment_at(service_date, seconds))


def minutes_until(moment: datetime, now: datetime) -> int:
    """Counts whole minutes from now to a moment.

    Args:
        moment: When the bus leaves.
        now: Now.

    Returns:
        Minutes, never below zero.
    """
    return max(0, int((moment - now).total_seconds() // 60))


def scheduled_at(day: Day, stop: str) -> list[tuple[int, str]]:
    """Reads every trip a rider can board at a stop on one day.

    Args:
        day: The service day.
        stop: The stop.

    Returns:
        (departure seconds, trip_id), soonest first.
    """
    positions = _positions.get(day)
    if positions is None:
        positions = {name: index for index, name in enumerate(day.stops)}
        _positions[day] = positions
    if stop not in positions:
        return []

    leaving = np.flatnonzero((day.from_stops == positions[stop]) & day.boardable)
    departures = day.departures[leaving].tolist()
    trips = [day.trip_ids[trip] for trip in day.trip_of[leaving].tolist()]
    return sorted(zip(departures, trips))


def group_of(day: Day, trip: str, stamp: float) -> tuple[str, int] | None:
    """Reads which bus route and direction a trip belongs to.

    Args:
        day: The service day.
        trip: The trip.
        stamp: When the tables were scraped.

    Returns:
        (route, direction), or None when it isn't a bus.
    """
    route, _ = day.trips[trip]
    if route not in load_buses(stamp):
        return None
    direction = int(directions_of(day)[day.trip_index[trip]])
    return None if direction == UNKNOWN_DIRECTION else (route, direction)


def wait_for(
    when: Today,
    stop: str,
    group: tuple[str, int],
    scheduled: list[tuple[int, str]],
    live: list[Prediction] | None,
) -> Wait:
    """Works out the next two buses for one route and direction at a stop.

    Args:
        when: The service day running now.
        stop: The stop.
        group: (route, direction).
        scheduled: The group's timetable trips at the stop today.
        live: The stop's live times, or None without the feed.

    Returns:
        The wait.
    """
    now = when["now"]
    route, direction = group

    # 1. Live times for this group: each trip's visits to the stop, in trip order
    predicted: dict[str, list[Prediction]] = {}
    for prediction in live or []:
        if prediction["route"] == route and prediction["direction"] == direction:
            predicted.setdefault(prediction["trip"], []).append(prediction)
    for visits in predicted.values():
        visits.sort(key=lambda visit: visit["sequence"])
    cancelled = set()
    for trip, visits in predicted.items():
        if all(visit["dropped"] for visit in visits):
            cancelled.add(trip)

    # 2. Visits the feed no longer lists are done: a loop trip's last visits are the ones coming
    visit_counts = Counter(trip for _, trip in scheduled)
    passed = {
        trip: max(0, visit_counts[trip] - len(visits)) for trip, visits in predicted.items()
    }

    # 3. Timetable times, swapped for live ones where the feed has them
    times: list[tuple[datetime, bool]] = []
    for seconds, trip in scheduled:
        visits = predicted.get(trip)
        if not visits:
            if trip not in predicted and seconds >= when["seconds"] - LATE_SECONDS:
                times.append((moment_at(when["date"], seconds), False))
            continue

        # Skip a visit the bus has already made
        if passed[trip] > 0:
            passed[trip] -= 1
            continue
        prediction = visits.pop(0)

        # A timetable bus due before one the feed sees has likely gone
        times = [entry for entry in times if entry[1]]
        if not prediction["dropped"] and prediction["departs"] is not None:
            times.append((prediction["departs"], True))

    # 4. Trips the feed added
    for visits in predicted.values():
        for prediction in visits:
            if not prediction["dropped"] and prediction["departs"] is not None:
                times.append((prediction["departs"], True))

    coming = sorted(entry for entry in times if entry[0] >= now)
    if not coming:
        return Wait(last=None, live=False, next=None, then=None, first=first_bus(when, stop, group))

    # 5. The day's last bus: the only one coming, with no other timetable trip left
    left = [
        seconds
        for seconds, trip in scheduled
        if seconds >= when["seconds"] and trip not in cancelled
    ]
    is_last = len(coming) == 1 and len(left) <= 1

    # 6. Return the next two
    soonest, is_live = coming[0]
    return Wait(
        last=clock_of(soonest) if is_last else None,
        live=is_live,
        next=minutes_until(soonest, now),
        then=minutes_until(coming[1][0], now) if len(coming) > 1 else None,
        first=None,
    )


def warm_buses(now: datetime) -> None:
    """Works out today's and tomorrow's trip directions before the first bus request needs them.

    Args:
        now: Now.
    """
    when = today(now)
    _, next_day = tomorrow_of(when)
    directions_of(when["day"])
    directions_of(next_day)


def first_bus(when: Today, stop: str, group: tuple[str, int]) -> str | None:
    """Finds the first bus at a stop on the next service day.

    Args:
        when: The service day running now.
        stop: The stop.
        group: (route, direction).

    Returns:
        Its clock time, or None when nothing runs then.
    """
    following, day = tomorrow_of(when)
    for seconds, trip in scheduled_at(day, stop):
        if group_of(day, trip, when["stamp"]) == group:
            return clock_at(following, seconds)
    return None


def wait_at(when: Today, route: str, direction: int, stop: str) -> Wait:
    """Works out the next buses for one route and direction at a stop.

    Args:
        when: The service day running now.
        route: The route.
        direction: The direction.
        stop: The stop.

    Returns:
        The wait.
    """
    group = (route, direction)
    scheduled = [
        (seconds, trip)
        for seconds, trip in scheduled_at(when["day"], stop)
        if group_of(when["day"], trip, when["stamp"]) == group
    ]
    return wait_for(when, stop, group, scheduled, live_times(stop))


def bus_spots(line: Line, direction: int, route: str) -> list[BusSpot] | None:
    """Places a route's live buses along a line.

    Args:
        line: The line.
        direction: Its direction.
        route: The route.

    Returns:
        Each bus along the line, nearest the start first, or None without the feed.
    """
    vehicles = live_buses(route)
    if vehicles is None:
        return None
    index = {stop: at for at, stop in enumerate(line["stops"])}
    spots = []
    for vehicle in vehicles:
        if vehicle["direction"] != direction or vehicle["stop"] not in index:
            continue
        at = index[vehicle["stop"]]
        spot = float(at) if vehicle["stopped"] else max(at - BETWEEN_STOPS, 0.0)
        spots.append(BusSpot(id=vehicle["id"], spot=spot))
    return sorted(spots, key=lambda bus: bus["spot"])


def spacing(line: Line, seconds: int) -> int | None:
    """Works out how often buses leave around now.

    Args:
        line: The line.
        seconds: Now, as seconds into the service day.

    Returns:
        Minutes between buses, or None when too few run.
    """
    starts = [
        start
        for start in line["starts"]
        if seconds - SPACING_BEFORE <= start <= seconds + SPACING_AFTER
    ]
    if len(starts) < SPACING_TRIPS:
        return None
    gaps = [later - earlier for earlier, later in pairwise(starts)]
    return max(1, round(median(gaps) / 60))


def route_stop(stops: dict[str, BusStop], stop_id: str) -> RouteStop:
    """Describes one stop on a line, by its id when the stop list lacks it.

    Args:
        stops: Every bus stop.
        stop_id: The stop.

    Returns:
        The stop.
    """
    known = stops.get(stop_id)
    if known is None:
        return RouteStop(code=stop_id, name=stop_id, stop=stop_id)
    return RouteStop(code=known["code"], name=known["name"], stop=stop_id)


def route_page(
    now: datetime, route: str, direction: int | None, stop: str | None
) -> RoutePage | None:
    """Builds the bus page for one route.

    Args:
        now: Now.
        route: The route.
        direction: The direction asked for, or None for the first.
        stop: The rider's stop, or None.

    Returns:
        The page, or None when the route isn't a bus.
    """
    when = today(now)
    bus = load_buses(when["stamp"]).get(route)
    if bus is None:
        return None

    # 1. Today's lines, with tomorrow's for a direction that only runs then
    following, next_day = tomorrow_of(when)
    lines = lines_of(when["day"], route)
    later = lines_of(next_day, route)
    shown = later | lines
    if not shown:
        return None
    if direction not in shown:
        direction = min(shown)
    line = shown[direction]
    runs_today = direction in lines

    # 2. Running if a trip is under way or a bus is out
    seconds = when["seconds"]
    trips = zip(line["starts"], line["ends"])
    buses = bus_spots(line, direction, route) if runs_today else []
    under_way = runs_today and any(start <= seconds <= end for start, end in trips)
    running = under_way or bool(buses)

    # 3. When the first bus of the next run leaves
    first_leaves = None
    upcoming = [start for start in line["starts"] if start > seconds] if runs_today else []
    if not running and upcoming:
        first_leaves = clock_at(when["date"], upcoming[0])
    elif not running and direction in later:
        first_leaves = clock_at(following, later[direction]["starts"][0])

    # 4. The rider's stop, when this direction serves it on any pattern
    stops = load_bus_stops(when["stamp"])
    is_served = stop is not None and (stop in line["stops"] or stop in line["others"])

    # 5. Return the page
    return RoutePage(
        name=bus["name"],
        wait=wait_at(when, route, direction, stop) if is_served else None,
        buses=buses,
        every=spacing(line, seconds) if running else None,
        route=route,
        stops=[route_stop(stops, stop_id) for stop_id in line["stops"]],
        number=bus["number"],
        others=[route_stop(stops, stop_id) for stop_id in line["others"]],
        running=running,
        direction=direction,
        your_stop=route_stop(stops, stop) if is_served else None,
        directions=[Direction(toward=shown[way]["toward"], direction=way) for way in sorted(shown)],
        first_leaves=first_leaves,
    )


def board_at(when: Today, stop: str) -> StopBoard | None:
    """Builds one stop's board: every route and direction leaving it, soonest first.

    Args:
        when: The service day running now.
        stop: The stop.

    Returns:
        The board, or None when it isn't a bus stop.
    """
    stops = load_bus_stops(when["stamp"])
    if stop not in stops:
        return None
    buses = load_buses(when["stamp"])
    day = when["day"]

    # 1. Today's trips at the stop, grouped by route and direction
    groups: dict[tuple[str, int], list[tuple[int, str]]] = {}
    passed: dict[tuple[str, int], str] = {}
    upcoming: dict[tuple[str, int], str] = {}
    for seconds, trip in scheduled_at(day, stop):
        group = group_of(day, trip, when["stamp"])
        if group is None:
            continue
        groups.setdefault(group, []).append((seconds, trip))

        # The next trip's headsign, or the last one's when none are left
        _, headsign = day.trips[trip]
        if seconds >= when["seconds"]:
            upcoming.setdefault(group, headsign)
        else:
            passed[group] = headsign
    signs = passed | upcoming

    # 2. Add the groups only the feed knows about
    live = live_times(stop)
    for prediction in live or []:
        group = (prediction["route"], prediction["direction"])
        if prediction["route"] in buses and group not in groups:
            groups[group] = []
            signs[group] = prediction["headsign"]

    # 3. One row per group, soonest first, then the ones done for the day
    rows = [
        Departure(
            wait=wait_for(when, stop, (route, direction), scheduled, live),
            route=route,
            number=buses[route]["number"],
            toward=signs.get((route, direction), ""),
            direction=direction,
        )
        for (route, direction), scheduled in groups.items()
    ]
    rows.sort(key=lambda row: (row["wait"]["next"] is None, row["wait"]["next"] or 0))

    # 4. Return the board
    found = stops[stop]
    return StopBoard(
        code=found["code"], name=found["name"], rows=rows, stop=stop, town=found["town"]
    )


def stop_board(now: datetime, stop: str) -> StopBoard | None:
    """Builds the stop page: every bus leaving a stop, soonest first.

    Args:
        now: Now.
        stop: The stop.

    Returns:
        The page, or None when it isn't a bus stop.
    """
    return board_at(today(now), stop)


def saved_board(now: datetime, buses: list[tuple[str, int, str]], stops: list[str]) -> Board:
    """Reads the next times for every saved bus and stop.

    Args:
        now: Now.
        buses: (route, direction, stop) for each saved bus.
        stops: Each saved stop.

    Returns:
        One entry per saved bus and stop that still exists.
    """
    when = today(now)
    routes = load_buses(when["stamp"])
    known = load_bus_stops(when["stamp"])
    _, next_day = tomorrow_of(when)

    # 1. Read the live times at every saved stop in one call
    every_stop = [stop for _, _, stop in buses] + stops
    live_times_at([stop for stop in every_stop if stop in known])

    # 2. One card per saved bus whose route and stop still exist
    cards = []
    for route, direction, stop in buses:
        if route not in routes or stop not in known:
            continue
        line = lines_of(when["day"], route).get(direction)
        if line is None:
            line = lines_of(next_day, route).get(direction)
        cards.append(
            SavedBus(
                stop=stop,
                wait=wait_at(when, route, direction, stop),
                route=route,
                number=routes[route]["number"],
                toward=line["toward"] if line else "",
                direction=direction,
                stop_name=known[stop]["name"],
            )
        )

    # 3. One board per saved stop that still exists
    boards = []
    for stop in stops:
        board = board_at(when, stop)
        if board is not None:
            boards.append(board)
    return Board(buses=cards, stops=boards)
