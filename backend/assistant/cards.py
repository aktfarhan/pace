"""Assemble the structured card an answer carries."""

import json
import sys
from datetime import datetime
from typing import Literal, TypedDict

from backend.assistant.retrieve import Row
from backend.planner.access import Access, trip_access
from backend.planner.fares import Fare, Ride, trip_fare


class Departure(TypedDict):
    """One route leaving one stop in one direction."""

    source: str
    route_id: str
    short_name: str
    label: str
    route_type: int
    color: str
    station: str
    destination: str
    times: list[str]
    live: bool


class DeparturesCard(TypedDict):
    """What is leaving a stop, soonest first."""

    kind: Literal["departures"]
    departures: list[Departure]
    retrieved_at: str


class EdgeDirection(TypedDict):
    """One direction's first or last departure."""

    source: str
    destination: str
    time: str


class EdgeCard(TypedDict):
    """The first or last departures at a stop, one per direction."""

    kind: Literal["edge"]
    edge: str
    route_id: str
    label: str
    station: str
    day: str
    directions: list[EdgeDirection]
    retrieved_at: str


class WalkLeg(TypedDict):
    """One walk, or a transfer inside a station."""

    kind: Literal["walk"]
    source: str
    destination: str
    transfer: bool
    depart: str
    arrive: str


class RideLeg(TypedDict):
    """One ride from boarding to alighting."""

    kind: Literal["ride"]
    source: str
    route_id: str
    label: str
    destination: str
    depart: str
    arrive: str
    next_departures: list[str]


class StopLeg(TypedDict):
    """A stop on the way, where one part of a trip ends and the next begins."""

    kind: Literal["stop"]  # Always "stop"
    at: tuple[float, float]  # Where the stop is, (lat, lon)
    arrive: str  # When the rider gets there, ISO
    depart: str  # When the next part leaves, ISO
    source: str  # The plan row it comes from
    destination: str  # The stop's name


class TripCard(TypedDict):
    """One planned trip."""

    kind: Literal["trip"]
    origin: str
    destination: str
    origin_at: tuple[float, float]
    destination_at: tuple[float, float]
    depart: str
    arrive: str
    transfers: int
    live: bool
    service_date: str
    deadline: str | None
    legs: list[WalkLeg | RideLeg | StopLeg]
    fare: Fare | None
    access: Access | None
    retrieved_at: str


class Spot(TypedDict):
    """One trip end already found."""

    label: str
    lat: float
    lon: float


class Picked(TypedDict):
    """A trip to plan with no question to read."""

    query: str
    origin: str | Spot
    destination: str | Spot
    day: str | None
    deadline: str | None
    leave_at: str | None
    stops: list[str | Spot]


class Choice(TypedDict):
    """One place offered when a trip's end wasn't clear."""

    label: str
    question: str
    pick: Picked


class ChoicesCard(TypedDict):
    """Places to pick from when a trip's end wasn't found or was unclear."""

    kind: Literal["choices"]
    choices: list[Choice]


type Card = DeparturesCard | EdgeCard | TripCard | ChoicesCard


def card_sources(card: Card | None) -> set[str]:
    """Collects every chunk id a card stands on.

    Args:
        card: The card an answer draws, or None.

    Returns:
        The ids the card cites.
    """
    if card is None:
        return set()

    if card["kind"] == "trip":
        sources = {"plan:summary"}
        for leg in card["legs"]:
            sources.add(leg["source"])
        return sources

    if card["kind"] == "edge":
        return {direction["source"] for direction in card["directions"]}

    if card["kind"] == "choices":
        return set()

    return {departure["source"] for departure in card["departures"]}


def departures_card(chunks: list[Row]) -> DeparturesCard | None:
    """Builds the card a next-departures answer carries.

    Args:
        chunks: The rows the answer stands on.

    Returns:
        The card, or None.
    """
    departures: list[Departure] = []
    retrieved_at = ""
    for chunk_id, kind, _, metadata, _ in chunks:
        if kind != "schedule":
            continue
        if metadata.get("edge") is not None or "departure_times" not in metadata:
            return None

        retrieved_at = metadata["retrieved_at"]
        departures.append(
            {
                "source": chunk_id,
                "route_id": metadata["route_id"],
                "short_name": metadata["short_name"],
                "label": metadata["label"],
                "route_type": metadata["route_type"],
                "color": metadata["color"],
                "station": metadata["station"],
                "destination": metadata["destination"],
                "times": metadata["departure_times"],
                "live": metadata["live"],
            }
        )

    if not departures:
        return None

    # Soonest first, across every route at the stop
    departures.sort(key=lambda departure: datetime.fromisoformat(departure["times"][0]))
    return {
        "kind": "departures",
        "departures": departures,
        "retrieved_at": retrieved_at,
    }


def edge_card(chunks: list[Row]) -> EdgeCard | None:
    """Builds the card a first-or-last-departure answer carries.

    Args:
        chunks: The rows the answer stands on.

    Returns:
        The card, or None.
    """
    # Get the first-or-last rows
    rows = []
    for chunk_id, kind, _, metadata, _ in chunks:
        if kind == "schedule" and metadata.get("edge") is not None:
            rows.append((chunk_id, metadata))

    if not rows:
        return None

    # A card reads as one route at one stop asking one question
    first = rows[0][1]
    for _, metadata in rows:
        if (
            metadata["route_id"] != first["route_id"]
            or metadata["edge"] != first["edge"]
            or metadata["stop_id"] != first["stop_id"]
        ):
            return None

    # One column per destination
    directions: list[EdgeDirection] = []
    for chunk_id, metadata in sorted(
        rows, key=lambda row: (row[1]["direction_id"], row[1]["destination"])
    ):
        directions.append(
            {
                "source": chunk_id,
                "destination": metadata["destination"],
                "time": metadata["departure_times"][0],
            }
        )

    return {
        "kind": "edge",
        "edge": first["edge"],
        "route_id": first["route_id"],
        "label": first["label"],
        "station": first["station"],
        "day": first["day"],
        "directions": directions,
        "retrieved_at": first["retrieved_at"],
    }


def trip_card(chunks: list[Row]) -> TripCard | None:
    """Builds the card a trip-plan answer carries.

    Args:
        chunks: The rows the answer is on.

    Returns:
        The card, or None.
    """
    summary = None
    legs: list[WalkLeg | RideLeg | StopLeg] = []
    rides: list[Ride] = []
    part_rides: list[list[Ride]] = [[]]
    for chunk_id, kind, _, metadata, _ in chunks:
        if kind != "plan":
            continue

        if chunk_id == "plan:none":
            return None

        if chunk_id == "plan:summary":
            summary = metadata
            continue

        # A stop ends one part of the trip; the next part's rides are priced on their own
        if "stop" in metadata:
            legs.append(
                StopLeg(
                    kind="stop",
                    at=metadata["stop_at"],
                    arrive=metadata["arrive"],
                    depart=metadata["depart"],
                    source=chunk_id,
                    destination=metadata["stop"],
                )
            )
            part_rides.append([])
            continue

        if "route_id" in metadata:
            ride = Ride(
                depart=metadata["depart"],
                route_id=metadata["route_id"],
                board_stop=metadata["board_stop"],
                alight_stop=metadata["alight_stop"],
            )
            rides.append(ride)
            part_rides[-1].append(ride)
            legs.append(
                {
                    "kind": "ride",
                    "source": chunk_id,
                    "route_id": metadata["route_id"],
                    "label": metadata["label"],
                    "destination": metadata["alight_station"],
                    "depart": metadata["depart"],
                    "arrive": metadata["arrive"],
                    "next_departures": [],
                }
            )
        else:
            legs.append(
                {
                    "kind": "walk",
                    "source": chunk_id,
                    "destination": metadata["to"],
                    "transfer": metadata["from"] == metadata["to"],
                    "depart": metadata["depart"],
                    "arrive": metadata["arrive"],
                }
            )

    if summary is None or not legs:
        return None

    # Price each part as its own trip, since a rider leaving at a stop pays again
    part_fares = [trip_fare(part) for part in part_rides if part]
    fare = None
    if part_fares and all(part_fare is not None for part_fare in part_fares):
        fare = Fare(
            media=part_fares[0]["media"],
            amount=round(sum(part_fare["amount"] for part_fare in part_fares), 2),
        )

    return {
        "kind": "trip",
        "origin": summary["origin_label"],
        "destination": summary["destination_label"],
        "origin_at": summary["origin_at"],
        "destination_at": summary["destination_at"],
        "depart": summary["depart"],
        "arrive": summary["arrive"],
        "transfers": summary["transfers"],
        "live": summary["live"],
        "service_date": summary["service_date"],
        "deadline": summary["deadline"],
        "legs": legs,
        "fare": fare,
        "access": trip_access(rides),
        "retrieved_at": summary["retrieved_at"],
    }


def choices_card(chunks: list[Row]) -> ChoicesCard | None:
    """Builds the card an unfound trip end carries.

    Args:
        chunks: The rows the answer stands on.

    Returns:
        The card, or None when there is nothing to pick.
    """
    for chunk_id, _, _, metadata, _ in chunks:
        if chunk_id == "plan:unfound" and metadata["choices"]:
            return {"kind": "choices", "choices": metadata["choices"]}
    return None


def build_card(intent: str, chunks: list[Row]) -> Card | None:
    """Picks the card an answer of this intent carries.

    Args:
        intent: The query's domain label.
        chunks: The rows the answer stands on.

    Returns:
        The card, or None when the intent has no card.
    """
    if intent == "route":
        return trip_card(chunks)

    # Leave-by questions have a plan instead of departures
    if intent == "schedule":
        return trip_card(chunks) or edge_card(chunks) or departures_card(chunks)
    return None


if __name__ == "__main__":
    from backend.assistant.parse import read_question
    from backend.planner.trip import plan_trip
    from backend.mbta.schedules import fetch_departures

    query = sys.argv[1]
    parsed = read_question(query)
    if parsed["intent"] == "route" or parsed["deadline"]:
        chunks = plan_trip(query, parsed)
    else:
        chunks = fetch_departures(parsed)
    card = build_card(parsed["intent"], chunks)
    print(json.dumps(card, indent=2))
