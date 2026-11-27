"""Find bus routes and bus stops, and the order each route's stops come in."""

import re
import threading
from collections import Counter
from functools import lru_cache
from typing import TypedDict
from weakref import WeakKeyDictionary

import numpy as np

from backend.planner.days import Day
from backend.planner.timetable import read_table

# GTFS marks a bus with this route type and vehicle type
BUS_TYPE = 3
BUS_VEHICLE = "3"

# A trip the tables give no direction for
UNKNOWN_DIRECTION = -1

# Routes the MBTA hides from riders, like rail shuttles
UNLISTED = "1"

# Results per kind in one search
MOST_FOUND = 5

# Typed words this short only match a route number
SHORTEST_NAME_MATCH = 3

# Words the MBTA spells out in route names
SHORTER_WORDS = {"Street": "St", "Avenue": "Ave", "Road": "Rd", "Center": "Ctr"}

# Ends of a route name that say nothing alone
COMPASS = {"North", "South", "East", "West"}

# Words dropped from a route's ends
DROPPED_WORDS = (" Station", " Square")

# Words riders say shorter in stop names
STOP_WORDS = {"Massachusetts Ave": "Mass Ave"}

# How well a stop matches a search, best first
SIGN_MATCH = 0
LEAD_MATCH = 1
NAME_MATCH = 2

# Typed words read the way stop names write them
TYPED_WORDS = {"massachusetts": "mass", "street": "st", "avenue": "ave", "@": "at"}

# Which way each trip runs, worked out once per day
_directions: WeakKeyDictionary[Day, np.ndarray] = WeakKeyDictionary()

# Guards working out a day's directions, so request threads don't each read trips.txt
_directions_lock = threading.Lock()

# The order each route's stops come in, worked out once per day
_lines: WeakKeyDictionary[Day, dict[str, dict[int, "Line"]]] = WeakKeyDictionary()


class BusStop(TypedDict):
    """One bus stop."""

    stop: str
    name: str
    code: str
    town: str


class Bus(TypedDict):
    """One bus route."""

    route: str
    number: str
    name: str


class Found(TypedDict):
    """What a search finds."""

    buses: list[Bus]
    stops: list[BusStop]


class Line(TypedDict):
    """One direction of a route on one day."""

    ends: list[int]
    stops: list[str]
    starts: list[int]
    toward: str
    others: list[str]


def short_end(end: str) -> str:
    """Shortens one end of a route's name.

    Args:
        end: An end as the MBTA writes it ("Nubian Station").

    Returns:
        The end as riders say it ("Nubian").
    """
    for dropped in DROPPED_WORDS:
        trimmed = end.removesuffix(dropped)
        if trimmed != end and trimmed not in COMPASS:
            end = trimmed
    for word, short in SHORTER_WORDS.items():
        end = re.sub(rf"\b{word}\b", short, end)
    return end


def route_name(long_name: str) -> str:
    """Shortens a route's full name.

    Args:
        long_name: "Harvard Square - Nubian Station".

    Returns:
        "Harvard - Nubian".
    """
    return " - ".join(short_end(end.strip()) for end in long_name.split(" - "))


def stop_name(name: str) -> str:
    """Shortens a stop's name the way riders say it.

    Args:
        name: The name as the MBTA writes it ("Massachusetts Ave @ Bow St").

    Returns:
        The name riders know ("Mass Ave @ Bow St").
    """
    for word, short in STOP_WORDS.items():
        name = name.replace(word, short)
    return name


def words_of(text: str) -> list[str]:
    """Splits a name or a typed search into plain words.

    Args:
        text: The name or search.

    Returns:
        Lower-case words, spelled the way stop names spell them.
    """
    words = re.findall(r"[a-z0-9@]+", text.lower())
    return [TYPED_WORDS.get(word, word) for word in words]


@lru_cache(maxsize=1)
def load_buses(scraped_at: float) -> dict[str, Bus]:
    """Loads every bus route riders can take.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        route_id -> the route.
    """
    buses = {}
    for row in read_table("routes.txt"):
        if int(row["route_type"]) != BUS_TYPE or row["listed_route"] == UNLISTED:
            continue
        buses[row["route_id"]] = Bus(
            route=row["route_id"],
            number=row["route_short_name"],
            name=route_name(row["route_long_name"]),
        )
    return buses


@lru_cache(maxsize=1)
def load_bus_stops(scraped_at: float) -> dict[str, BusStop]:
    """Loads every bus stop.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        stop_id -> the stop.
    """
    stops = {}
    for row in read_table("stops.txt"):
        if row["vehicle_type"] != BUS_VEHICLE or row["location_type"] not in ("", "0"):
            continue
        stops[row["stop_id"]] = BusStop(
            stop=row["stop_id"],
            name=stop_name(row["stop_name"]),
            code=row["stop_code"] or row["stop_id"],
            town=row["municipality"],
        )
    return stops


def directions_of(day: Day) -> np.ndarray:
    """Reads which way each of a day's trips runs, working it out the first time.

    Args:
        day: The service day.

    Returns:
        One direction id (0 or 1) per trip, in the day's trip order; -1 when unknown.
    """
    directions = _directions.get(day)
    if directions is not None:
        return directions

    # Read trips.txt once, with any other thread asking for the same day waiting on it
    with _directions_lock:
        directions = _directions.get(day)
        if directions is None:
            directions = np.full(len(day.trip_ids), UNKNOWN_DIRECTION, dtype=np.int8)
            for row in read_table("trips.txt"):
                index = day.trip_index.get(row["trip_id"])
                if index is not None:
                    directions[index] = int(row["direction_id"])
            _directions[day] = directions
    return directions


def search(typed: str, scraped_at: float) -> Found:
    """Finds the routes and stops a search could mean.

    Args:
        typed: What the rider typed.
        scraped_at: When the tables were scraped.

    Returns:
        Up to five of each.
    """
    return Found(buses=find_buses(typed, scraped_at), stops=find_stops(typed, scraped_at))


def find_buses(typed: str, scraped_at: float) -> list[Bus]:
    """Finds the routes a typed number or name could be.

    Args:
        typed: What the rider typed.
        scraped_at: When the tables were scraped.

    Returns:
        Up to five routes, exact numbers first.
    """
    typed = typed.strip().lower()
    if not typed:
        return []
    found = []
    for bus in load_buses(scraped_at).values():
        number = bus["number"].lower()
        named = len(typed) >= SHORTEST_NAME_MATCH and typed in bus["name"].lower()
        if number.startswith(typed) or named:
            found.append(bus)

    # Exact number, then numbers that start with it, then shortest first
    def rank(bus: Bus) -> tuple:
        number = bus["number"].lower()
        return (number != typed, not number.startswith(typed), len(number), number)

    return sorted(found, key=rank)[:MOST_FOUND]


def holds_every(words: list[str], wanted: list[str]) -> bool:
    """Checks that every typed word starts some word of a name.

    Args:
        words: The name's words.
        wanted: The typed words.

    Returns:
        Whether the name matches.
    """
    for part in wanted:
        if not any(word.startswith(part) for word in words):
            return False
    return True


def leads_with(words: list[str], wanted: list[str]) -> bool:
    """Checks that a name starts with the typed words, the last one maybe half typed.

    Args:
        words: The name's words.
        wanted: The typed words.

    Returns:
        Whether the name opens with them.
    """
    if len(words) < len(wanted):
        return False
    return all(word.startswith(part) for word, part in zip(words, wanted))


def find_stops(typed: str, scraped_at: float) -> list[BusStop]:
    """Finds the stops a typed name or sign number could be.

    Args:
        typed: What the rider typed.
        scraped_at: When the tables were scraped.

    Returns:
        Up to five stops: sign numbers, then names that start with the words, then the rest.
    """
    wanted = words_of(typed)
    if not wanted:
        return []
    code = typed.strip()

    found = []
    for stop in load_bus_stops(scraped_at).values():
        # The number on the stop's sign
        if stop["code"] == code:
            found.append((SIGN_MATCH, 0, stop))
            continue

        # Every typed word starts a word in the name
        words = words_of(stop["name"])
        if holds_every(words, wanted):
            rank = LEAD_MATCH if leads_with(words, wanted) else NAME_MATCH
            found.append((rank, len(stop["name"]), stop))

    found.sort(key=lambda entry: entry[:2])
    return [stop for _, _, stop in found[:MOST_FOUND]]


def build_lines(day: Day, route: str) -> dict[int, Line]:
    """Works out a route's usual stops in each direction on one day.

    Args:
        day: The service day.
        route: The route.

    Returns:
        direction id -> the line, for each direction that runs that day.
    """
    directions = directions_of(day)
    patterns: dict[int, Counter] = {}
    signs: dict[tuple, Counter] = {}
    times: dict[int, list[tuple[int, int]]] = {}

    for trip_id, (trip_route, headsign) in day.trips.items():
        if trip_route != route:
            continue
        index = day.trip_index[trip_id]
        direction = int(directions[index])
        if direction == UNKNOWN_DIRECTION:
            continue

        # The trip's stops, the first one and then each one it reaches
        part = day.trip_order[day.trip_starts[index] : day.trip_starts[index + 1]]
        if not len(part):
            continue
        stops = (int(day.from_stops[part[0]]), *day.to_stops[part].tolist())

        patterns.setdefault(direction, Counter())[stops] += 1
        signs.setdefault((direction, stops), Counter())[headsign] += 1
        times.setdefault(direction, []).append(
            (int(day.departures[part[0]]), int(day.arrivals[part[-1]]))
        )

    lines = {}
    for direction, counted in patterns.items():
        # The pattern most trips run
        ranked = counted.most_common()
        stops = ranked[0][0]
        toward = signs[(direction, stops)].most_common(1)[0][0]
        runs = sorted(times[direction])

        # Stops only the other patterns board at, the busiest patterns first
        main = set(stops)
        others = {}
        for pattern, _ in ranked[1:]:
            for stop in pattern[:-1]:
                if stop not in main:
                    others.setdefault(stop, None)

        lines[direction] = Line(
            ends=[end for _, end in runs],
            stops=[day.stops[stop] for stop in stops],
            starts=[start for start, _ in runs],
            toward=toward,
            others=[day.stops[stop] for stop in others],
        )
    return lines


def lines_of(day: Day, route: str) -> dict[int, Line]:
    """Reads a route's lines on one day, working them out the first time.

    Args:
        day: The service day.
        route: The route.

    Returns:
        direction id -> the line.
    """
    routes = _lines.setdefault(day, {})
    if route not in routes:
        routes[route] = build_lines(day, route)
    return routes[route]
