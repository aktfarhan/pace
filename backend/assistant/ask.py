"""End-to-end: read a query, then answer it from a planned trip or from retrieved chunks."""

import re
import sys
from collections.abc import Iterator
from datetime import datetime
from difflib import SequenceMatcher

import httpx

from backend.assistant.parse import ParsedQuery
from backend.core.clock import ZONE, now_in_boston
from backend.mbta.alerts import blocking_alerts, fetch_alerts
from backend.mbta.stations import find_stations, station_named
from backend.assistant.cards import (
    Picked,
    Spot,
    TripCard,
    build_card,
    card_sources,
    choices_card,
    trip_card,
)
from backend.assistant.check import is_meant
from backend.assistant.generate import Answer, generate
from backend.planner.trip import as_typed, ends_only, plan_trip
from backend.assistant.retrieve import Row, retrieve
from backend.geo.geocode import normalize_query
from backend.geo.streets import Place
from backend.reliability.risk import risk_for
from backend.mbta.schedules import (
    NO_DEPARTURES,
    fetch_departures,
    live_departures,
    requested_date,
)
from backend.planner.rows import is_plan, summary_of
from backend.planner.timetable import service_date_at
from backend.saved.keywords import name_key, read_with_saved
from backend.saved.places import saved_spots

# Midday on the asked date
ALERT_HOUR = 12

# Responses for refusals
REFUSALS = {
    "off-topic": "Pace covers MBTA transit. That falls outside the scope.",
    "low-confidence": "The available sources don't cover that with enough certainty.",
    "outside-service-area": "Pace couldn't find {place} in the MBTA area.",
}

# How close a typed place's spelling has to be to a found name to pass as a typo of it
TYPO_CUTOFF = 0.8

# A stage starting, or the finished answer
Event = tuple[str, dict]


def service_moment(parsed: ParsedQuery) -> str | None:
    """Turns the day a query asks about into a moment to check alerts at.

    Args:
        parsed: The classifier's read of the query.

    Returns:
        A Boston ISO timestamp on a later date, or None.
    """
    # The date the query asks about, unless that date is today
    now = now_in_boston()
    target = requested_date(parsed["day"], now)
    if target is None or target == service_date_at(now).isoformat():
        return None

    # That date at midday
    midday = datetime.fromisoformat(target).replace(hour=ALERT_HOUR, tzinfo=ZONE)
    return midday.isoformat()


def named_stations(parsed: ParsedQuery, saved: dict) -> list[str]:
    """Finds the stations the question's places name.

    Args:
        parsed: The read of the query.
        saved: The user's saved name keys.

    Returns:
        Station ids, origin first.
    """
    ids = []
    for place in (parsed["origin"], parsed["destination"]):
        if place in saved:
            continue
        for station in find_stations(place):
            if station["id"] not in ids:
                ids.append(station["id"])
    return ids


def refused(reason: str, intent: str, place: str | None = None) -> Answer:
    """Builds the answer for refusals.

    Args:
        reason: Reason for refusal.
        intent: The query's domain label.
        place: The place or places to name, for outside-service-area.

    Returns:
        A refusal carrying its own wording.
    """
    return {
        "answer": REFUSALS[reason].format(place=place),
        "intent": intent,
        "sources": [],
        "risk": None,
        "chance": None,
        "should_refuse": True,
        "refuse_reason": reason,
        "card": None,
    }


def unfound(plan: list, intent: str) -> Answer:
    """Builds the answer for a trip end that couldn't be found.

    Args:
        plan: The planner's unfound row.
        intent: The query's domain label.

    Returns:
        The planner's own words, with places to pick from.
    """
    return {
        "answer": plan[0][2],
        "intent": intent,
        "sources": [],
        "risk": None,
        "chance": None,
        "should_refuse": False,
        "refuse_reason": None,
        "card": choices_card(plan),
    }


def with_next_trains(card: TripCard, chunks: list[Row]) -> None:
    """Adds the next live departures to each ride on a trip card.

    Args:
        card: The trip card, changed in place.
        chunks: The rows the card was built from.
    """
    rides = []
    for leg in card["legs"]:
        if leg["kind"] == "ride":
            rides.append(leg)

    # The plan's ride rows come in the same order as the card's rides
    index = 0
    try:
        for _, kind, _, metadata, _ in chunks:
            if kind == "plan" and "route_id" in metadata and index < len(rides):
                rides[index]["next_departures"] = live_departures(
                    metadata["route_id"],
                    metadata["board_stop"],
                    metadata["alight_stop"],
                )
                index += 1
    except httpx.HTTPError:
        pass


def again_for(query: str, parsed: ParsedQuery, card: TripCard) -> Picked:
    """Shapes a planned trip so it can be planned again without the question.

    Args:
        query: The user's question.
        parsed: The read of the query.
        card: The trip card.

    Returns:
        The trip with its ends and stops as found.
    """
    origin_lat, origin_lon = card["origin_at"]
    end_lat, end_lon = card["destination_at"]

    # Each stop on the way, as found
    stops: list[str | Spot] = []
    for leg in card["legs"]:
        if leg["kind"] == "stop":
            stop_lat, stop_lon = leg["at"]
            stops.append(Spot(label=leg["destination"], lat=stop_lat, lon=stop_lon))

    return {
        "query": query,
        "origin": Spot(label=card["origin"], lat=origin_lat, lon=origin_lon),
        "destination": Spot(label=card["destination"], lat=end_lat, lon=end_lon),
        "day": parsed["day"],
        "deadline": parsed["deadline"],
        "leave_at": parsed.get("leave_at"),
        "stops": stops,
    }


def place_words(text: str) -> set[str]:
    """Reads a place's words the way the place search stores them.

    Args:
        text: A place as typed or as found.

    Returns:
        Its lowercase words, type words shortened.
    """
    return set(re.findall(r"[a-z0-9]+", normalize_query(text)))


def doubtful_matches(
    parsed: ParsedQuery, plan: list[Row], saved: dict[str, Place]
) -> list[tuple[str, str]]:
    """Picks the places the search matched loosely enough to need a check.

    Args:
        parsed: The read of the query.
        plan: A planned trip, its summary first.
        saved: The user's saved name key -> place.

    Returns:
        Each place as typed with the place found for it, when the found name neither
        holds every typed word nor is spelled nearly the same.
    """
    summary = summary_of(plan)
    typed_places = [parsed["origin"], *parsed["stops"], parsed["destination"]]
    found_places = [
        summary["origin_label"],
        *summary.get("stops", []),
        summary["destination_label"],
    ]
    matches = []
    for typed_place, found_place in zip(typed_places, found_places, strict=True):
        # Saved names and station names are matched exactly
        if name_key(typed_place) in saved or station_named(typed_place) is not None:
            continue

        # A found name holding every typed word, or spelled nearly the same, is the place typed
        if place_words(typed_place) <= place_words(found_place):
            continue
        if SequenceMatcher(None, typed_place, found_place.lower()).ratio() >= TYPO_CUTOFF:
            continue
        matches.append((typed_place, found_place))
    return matches


def answer_from_plan(query: str, parsed: ParsedQuery, plan: list[Row], intent: str) -> Answer:
    """Answers with a planned trip, in the planner's own words.

    Args:
        query: The user's question.
        parsed: The read of the query.
        plan: What plan_trip gave.
        intent: The query's domain label.

    Returns:
        The trip's answer, places to pick from, or a refusal when nothing was planned.
    """
    if not plan:
        return refused("low-confidence", intent)

    # A place that wasn't found needs no written answer
    if plan[0][0] == "plan:unfound":
        return unfound(plan, intent)

    # The planner's own words stand in for a written answer
    card = trip_card(plan)
    found = None
    if card is not None:
        with_next_trains(card, plan)
        found = risk_for(plan, now_in_boston())
    return {
        "answer": plan[0][2],
        "intent": intent,
        "sources": sorted(card_sources(card)),
        "risk": found["level"] if found else None,
        "chance": found["chance"] if found else None,
        "should_refuse": False,
        "refuse_reason": None,
        "card": card,
        "again": again_for(query, parsed, card) if card else None,
    }


def plan_picked(pick: Picked, code: str | None = None) -> Answer:
    """Plans a trip whose ends were picked, with no question to read.

    Args:
        pick: The trip, each end as text or a spot.
        code: The user's code.

    Returns:
        The trip's answer, or places to pick from.
    """
    saved = saved_spots(code)

    # A spot stands in for its place's text: both ends, then each stop on the way
    places = []
    for place in (pick["origin"], pick["destination"], *pick["stops"]):
        if isinstance(place, str):
            places.append(place)
            continue
        places.append(place["label"])
        saved[name_key(place["label"])] = Place(
            place_id=None,
            label=place["label"],
            kind="picked",
            lat=place["lat"],
            lon=place["lon"],
        )

    origin, destination, *stops = places
    parsed = ends_only(
        origin, destination, pick["day"], pick["deadline"], pick["leave_at"], stops
    )
    plan = plan_trip(pick["query"], parsed, saved=saved)
    return answer_from_plan(pick["query"], parsed, plan, "route")


def ask_stream(query: str, code: str | None = None) -> Iterator[Event]:
    """Runs the full pipeline.

    Args:
        query: The user's question.
        code: The user's code.

    Yields:
        ("stage", the stage starting) for each step,
        then ("answer", the answer).
    """
    yield ("stage", {"name": "classify"})
    saved = saved_spots(code)
    parsed = read_with_saved(query, saved)
    intent = parsed["intent"]
    if intent == "off-topic":
        yield ("answer", refused("off-topic", intent))
        return

    # Trip and leave-by answers come straight from a planned trip, with nothing to write
    is_leave_by = intent == "schedule" and bool(parsed["deadline"] and parsed["destination"])
    if intent == "route" or is_leave_by:
        yield ("stage", {"name": "plan"})
        plan = plan_trip(query, parsed, saved=saved)

        # A loosely matched place has to be the one the rider meant
        matches = doubtful_matches(parsed, plan, saved) if is_plan(plan) else []
        if matches and not is_meant(query, matches):
            doubtful_places = " or ".join(as_typed(query, typed) for typed, _ in matches)
            yield ("answer", refused("outside-service-area", intent, doubtful_places))
            return
        yield ("answer", answer_from_plan(query, parsed, plan, intent))
        return

    yield ("stage", {"name": "retrieve"})
    stations = named_stations(parsed, saved)
    chunks = retrieve(query, stations=stations)

    # Alert answers ground in live alerts
    if intent == "alert":
        yield ("stage", {"name": "alerts"})
        chunks = fetch_alerts(stations, parsed["route"]) + chunks

    # Schedule answers ground in departures
    if intent == "schedule":
        yield ("stage", {"name": "departures"})
        departures = fetch_departures(parsed)

        # The alert behind an empty schedule
        if not departures or departures[0][0] == NO_DEPARTURES:
            moment = service_moment(parsed)
            departures += blocking_alerts(stations, parsed["route"], moment)
        chunks = departures + chunks

    yield ("stage", {"name": "generate"})
    now = now_in_boston().isoformat()
    answer = generate(query, chunks, intent, now)

    # The generator refuses with an empty string
    if answer["should_refuse"] and not answer["answer"]:
        yield ("answer", refused("low-confidence", intent))
        return

    # The card the answer draws
    card = build_card(intent, chunks)
    answer["card"] = card
    answer["sources"] = sorted(set(answer["sources"]) | card_sources(card))
    yield ("answer", answer)


def ask(query: str) -> Answer:
    """Runs the full pipeline for one query.

    Args:
        query: The user's question.

    Returns:
        The generator's answer JSON.
    """
    for kind, payload in ask_stream(query):
        if kind == "answer":
            return payload


if __name__ == "__main__":
    query = sys.argv[1]
    result = ask(query)
    if result["should_refuse"]:
        print(result["answer"])
        print(f"[{result['refuse_reason']}]")
    else:
        print(result["answer"])
        print(f"sources: {result['sources']}")
