"""Turn a planned journey into citable plan rows."""

from datetime import date, datetime

from backend.assistant.cards import Choice
from backend.core.clock import moment_at
from backend.geo.geocode import Lookup
from backend.planner.ends import Endpoint, trip_times
from backend.assistant.retrieve import Row
from backend.mbta.schedules import clock, route_label


def service_moment(service_date: date, seconds: int) -> datetime:
    """Turns seconds into a service day back into datetime.

    Args:
        service_date: The service day's date.
        seconds: Seconds after that day's midnight.

    Returns:
        The full datetime.
    """
    return moment_at(service_date, seconds)


def service_clock(service_date: date, seconds: int) -> str:
    """Formats seconds into a service day as a readable clock time.

    Args:
        service_date: The service day's date.
        seconds: Seconds since the day's midnight.

    Returns:
        The clock time ("10:17 PM").
    """
    return clock(service_moment(service_date, seconds).isoformat())


def deadline_stamp(service_date: date, deadline: int | None) -> str | None:
    """Turns a deadline into the ISO moment.

    Args:
        service_date: The service day planned on.
        deadline: Seconds into that day, or None.

    Returns:
        The full datetime, or None.
    """
    if deadline is None:
        return None
    return service_moment(service_date, deadline).isoformat()


def station_name(stop_id: str, names: dict, parents: dict) -> str:
    """Returns the station-level name for a stop.

    Args:
        stop_id: A stop or platform id.
        names: stop_id -> name.
        parents: platform id -> parent station id.

    Returns:
        The parent station's name when it's available.
    """
    return names[parents.get(stop_id, stop_id)]


def render_none(text: str, retrieved_at: str) -> list[Row]:
    """Wraps a reason the trip cannot be planned as a plan row.

    Args:
        text: The reason, already written.
        retrieved_at: When the plan was computed.

    Returns:
        A single no-route row.
    """
    return [("plan:none", "plan", text, {"retrieved_at": retrieved_at}, 0.0)]


def render_unfound(
    typed: str, lookup: Lookup, choices: list[Choice], retrieved_at: str
) -> list[Row]:
    """Says which end of the trip couldn't be found.

    Args:
        typed: The end as the user wrote it.
        lookup: What the place search found.
        choices: One per place found, with the trip to plan if picked.
        retrieved_at: When the plan was computed.

    Returns:
        A single unfound row carrying the choices.
    """
    if lookup["problem"] == "unclear":
        text = f"There's more than one {typed}. Which one did you mean?"
    elif choices:
        text = f"Couldn't find {typed}. Did you mean one of these?"
    else:
        text = f"Couldn't find {typed}. Check the spelling, or add the town."
    metadata = {"retrieved_at": retrieved_at, "choices": choices}
    return [("plan:unfound", "plan", text, metadata, 0.0)]


def render_no_end(origin: str | None, retrieved_at: str) -> list[Row]:
    """Says the question names only one end of the trip.

    Args:
        origin: The start, or None when that is the missing end.
        retrieved_at: When the plan was computed.

    Returns:
        A single unfound row with no choices.
    """
    if origin is None:
        text = 'Where does the trip start? Try "from Park Street to Harvard".'
    else:
        text = f'Where are you going? Try "from {origin} to Park Street".'
    metadata = {"retrieved_at": retrieved_at, "choices": []}
    return [("plan:unfound", "plan", text, metadata, 0.0)]


def render_same_stop(retrieved_at: str) -> list[Row]:
    """When both ends of the trip are the same stop.

    Args:
        retrieved_at: When the plan was computed.

    Returns:
        A single no-route row.
    """
    return render_none("Origin and destination are the same stop.", retrieved_at)


def render_no_stop(endpoint: Endpoint, retrieved_at: str) -> list[Row]:
    """Says one end of the trip has no stop within walking distance.

    Args:
        endpoint: The end with nothing in reach.
        retrieved_at: When the plan was computed.

    Returns:
        A single no-route row.
    """
    text = f"No stop within walking distance of {endpoint['label']}."
    return render_none(text, retrieved_at)


def render_no_arrival(
    origin: Endpoint,
    destination: Endpoint,
    service_date: date,
    deadline: int,
    retrieved_at: str,
) -> list[Row]:
    """Says no trip arrives by the deadline asked for.

    Args:
        origin: Where the trip starts.
        destination: Where the trip ends.
        service_date: The service day planned on.
        deadline: The deadline in seconds into that day.
        retrieved_at: When the plan was computed.

    Returns:
        A single no-route row.
    """
    text = (
        f"No route from {origin['label']} arrives at "
        f"{destination['label']} by "
        f"{service_clock(service_date, deadline)}."
    )
    return render_none(text, retrieved_at)


def render_no_route(
    origin: Endpoint,
    destination: Endpoint,
    service_date: date,
    depart_seconds: int,
    retrieved_at: str,
) -> list[Row]:
    """Says nothing runs between the two ends from the time asked.

    Args:
        origin: Where the trip starts.
        destination: Where the trip ends.
        service_date: The service day planned on.
        depart_seconds: When the trip would start.
        retrieved_at: When the plan was computed.

    Returns:
        A single no-route row.
    """
    text = (
        f"No route found from {origin['label']} to "
        f"{destination['label']} as of "
        f"{service_clock(service_date, depart_seconds)}."
    )
    return render_none(text, retrieved_at)


def street_walk(
    from_name: str,
    to_name: str,
    service_date: date,
    depart_seconds: int,
    arrive_seconds: int,
    retrieved_at: str,
) -> tuple:
    """Renders one walk between the street and a stop.

    Args:
        from_name: Where the walk starts.
        to_name: Where the walk ends.
        service_date: The service day planned on.
        depart_seconds: When the walk starts.
        arrive_seconds: When the walk ends.
        retrieved_at: When the plan was computed.

    Returns:
        Tuple of (text, metadata) for one plan row.
    """
    minutes = (arrive_seconds - depart_seconds + 59) // 60
    return (
        f"Walk from {from_name} to {to_name}, ~{minutes} min.",
        {
            "from": from_name,
            "to": to_name,
            "depart": service_moment(service_date, depart_seconds).isoformat(),
            "arrive": service_moment(service_date, arrive_seconds).isoformat(),
            "estimated": True,
            "retrieved_at": retrieved_at,
        },
    )


def render_walk(
    origin: Endpoint,
    destination: Endpoint,
    service_date: date,
    depart_seconds: int,
    walk_seconds: int,
    retrieved_at: str,
    deadline: int | None,
) -> list[Row]:
    """Turns a trip made entirely on foot into citable plan rows.

    Args:
        origin: Where the trip starts.
        destination: Where the trip ends.
        service_date: The service day planned on.
        depart_seconds: When the walk starts.
        walk_seconds: How long the walk takes.
        retrieved_at: When the plan was computed.
        deadline: Seconds into the service day to arrive by, or None.

    Returns:
        A summary row and the walk itself.
    """
    arrive_seconds = depart_seconds + walk_seconds
    minutes = (walk_seconds + 59) // 60
    text = (
        f"{origin['label']} to {destination['label']}: leave "
        f"{service_clock(service_date, depart_seconds)}, arrive "
        f"{service_clock(service_date, arrive_seconds)}, ~{minutes} min on foot."
    )

    # A deadline compares departures, not arrivals
    if deadline is not None:
        text += " No ride leaves later."
    else:
        text += " No ride gets there sooner."
    metadata = {
        "origin_stop": None,
        "destination_stop": None,
        "origin_label": origin["label"],
        "destination_label": destination["label"],
        "origin_at": origin["point"],
        "destination_at": destination["point"],
        "depart": service_moment(service_date, depart_seconds).isoformat(),
        "arrive": service_moment(service_date, arrive_seconds).isoformat(),
        "transfers": 0,
        "service_date": service_date.isoformat(),
        "deadline": deadline_stamp(service_date, deadline),
        "estimated": True,
        "live": False,
        "retrieved_at": retrieved_at,
    }
    walk_text, walk_metadata = street_walk(
        origin["label"],
        destination["label"],
        service_date,
        depart_seconds,
        arrive_seconds,
        retrieved_at,
    )
    return [
        ("plan:summary", "plan", text, metadata, 0.0),
        ("plan:0", "plan", walk_text, walk_metadata, 0.0),
    ]


def render_legs(
    legs: list[dict],
    service_date: date,
    origin: Endpoint,
    destination: Endpoint,
    names: dict,
    parents: dict,
    routes: dict,
    trips: dict,
    retrieved_at: str,
    deadline: int | None,
) -> list[Row]:
    """Turns journey legs into citable plan rows.

    Args:
        legs: The journey's legs in travel order.
        service_date: The service day planned on.
        origin: Where the trip starts.
        destination: Where the trip ends.
        names: The display name for every stop.
        parents: Platform-to-station links.
        routes: The label fields for every route.
        trips: The route and headsign for every trip.
        retrieved_at: When the plan was computed.
        deadline: Seconds into the service day to arrive by, or None.

    Returns:
        Rows shaped like retrieved chunks.
    """
    first, last = legs[0], legs[-1]
    start_stop, end_stop, depart_seconds, arrive_seconds = trip_times(
        legs, origin, destination
    )

    # The walk between the street and the transit part
    start_walk = origin["walks"].get(start_stop, 0)
    end_walk = destination["walks"].get(end_stop, 0)

    # Rides minus one is the transfer count
    rides = 0
    for leg in legs:
        if leg["kind"] == "ride":
            rides += 1
    transfers = max(rides - 1, 0)

    # The summary row
    minutes = (arrive_seconds - depart_seconds + 59) // 60
    text = (
        f"{origin['label']} to {destination['label']}: leave "
        f"{service_clock(service_date, depart_seconds)}, arrive "
        f"{service_clock(service_date, arrive_seconds)}, {minutes} min."
    )

    # Transfer info
    if transfers == 1:
        text += " One transfer."
    elif transfers > 1:
        text += f" {transfers} transfers."

    text += " Scheduled times, not live."
    metadata = {
        "origin_stop": start_stop,
        "destination_stop": end_stop,
        "origin_label": origin["label"],
        "destination_label": destination["label"],
        "origin_at": origin["point"],
        "destination_at": destination["point"],
        "depart": service_moment(service_date, depart_seconds).isoformat(),
        "arrive": service_moment(service_date, arrive_seconds).isoformat(),
        "transfers": transfers,
        "service_date": service_date.isoformat(),
        "deadline": deadline_stamp(service_date, deadline),
        "live": False,
        "retrieved_at": retrieved_at,
    }
    rows = [("plan:summary", "plan", text, metadata, 0.0)]
    rendered = []

    # The walk from the street to the first stop
    start_name = station_name(start_stop, names, parents)
    if start_walk and start_name != origin["label"]:
        rendered.append(
            street_walk(
                origin["label"],
                start_name,
                service_date,
                depart_seconds,
                first["depart_seconds"],
                retrieved_at,
            )
        )

    # One row per leg
    for leg in legs:
        depart = service_moment(service_date, leg["depart_seconds"]).isoformat()
        arrive = service_moment(service_date, leg["arrive_seconds"]).isoformat()
        if leg["kind"] == "walk":
            minutes = (leg["arrive_seconds"] - leg["depart_seconds"] + 59) // 60
            from_name = station_name(leg["from_stop"], names, parents)
            to_name = station_name(leg["to_stop"], names, parents)

            # A walk inside a station is a platform transfer
            if from_name == to_name:
                text = f"Transfer at {to_name}"
            else:
                text = f"Walk from {from_name} to {to_name}"
            if minutes:
                text += f", {minutes} min"
            text += "."
            metadata = {
                "from_stop": leg["from_stop"],
                "to_stop": leg["to_stop"],
                "from": from_name,
                "to": to_name,
                "depart": depart,
                "arrive": arrive,
                "retrieved_at": retrieved_at,
            }
        else:
            route_id, headsign = trips[leg["trip_id"]]
            short_name, long_name, route_type = routes[route_id]
            label = route_label(short_name, long_name, route_type)
            alight_station = station_name(leg["alight_stop"], names, parents)
            text = (
                f"{label} toward {headsign} from "
                f"{station_name(leg['board_stop'], names, parents)}: board "
                f"{service_clock(service_date, leg['depart_seconds'])}, off at "
                f"{alight_station} "
                f"{service_clock(service_date, leg['arrive_seconds'])}."
            )
            metadata = {
                "route_id": route_id,
                "trip_id": leg["trip_id"],
                "board_stop": leg["board_stop"],
                "alight_stop": leg["alight_stop"],
                "label": label,
                "alight_station": alight_station,
                "depart": depart,
                "arrive": arrive,
                "live": False,
                "retrieved_at": retrieved_at,
            }
        rendered.append((text, metadata))

    # The walk from the last stop back to the street
    end_name = station_name(end_stop, names, parents)
    if end_walk and end_name != destination["label"]:
        rendered.append(
            street_walk(
                end_name,
                destination["label"],
                service_date,
                last["arrive_seconds"],
                arrive_seconds,
                retrieved_at,
            )
        )

    # Numbered once the walks are in place
    for index, (leg_text, leg_metadata) in enumerate(rendered):
        rows.append((f"plan:{index}", "plan", leg_text, leg_metadata, 0.0))

    return rows


def summary_of(rows: list[Row]) -> dict:
    """Reads a plan's summary.

    Args:
        rows: A plan's rows, its summary first.

    Returns:
        The summary row's metadata.
    """
    _, _, _, metadata, _ = rows[0]
    return metadata


def is_plan(rows: list[Row]) -> bool:
    """Checks whether rows are a planned trip, not the reason there's none.

    Args:
        rows: What plan_trip gave.

    Returns:
        Whether the first row is a plan summary.
    """
    if not rows:
        return False
    chunk_id, _, _, _, _ = rows[0]
    return chunk_id == "plan:summary"


def render_stop(number: int, arrived: dict, leaving: dict) -> Row:
    """Writes the row for a stop, where one part of a trip ends and the next begins.

    Args:
        number: The stop's place on the trip, counting from 1.
        arrived: The summary of the part that ends at the stop.
        leaving: The summary of the part that leaves it.

    Returns:
        The stop row.
    """
    text = (
        f"Stop at {arrived['destination_label']}: arrive {clock(arrived['arrive'])}, "
        f"leave {clock(leaving['depart'])}."
    )
    metadata = {
        "stop": arrived["destination_label"],
        "stop_at": arrived["destination_at"],
        "arrive": arrived["arrive"],
        "depart": leaving["depart"],
    }
    return (f"plan:stop:{number}", "plan", text, metadata, 0.0)


def render_joined(parts: list[list[Row]]) -> list[Row]:
    """Joins the plans for each part of a trip with stops into one plan.

    Args:
        parts: Each part's plan rows, in travel order, each starting with its summary.

    Returns:
        One summary for the whole trip, then every leg numbered in order, with a stop row
        between parts.
    """
    summaries = [summary_of(part) for part in parts]
    first, last = summaries[0], summaries[-1]
    stop_names = [summary["destination_label"] for summary in summaries[:-1]]
    is_live = any(summary["live"] for summary in summaries)

    # 1. Sum up the whole trip, from the first part's start to the last part's end
    duration = datetime.fromisoformat(last["arrive"]) - datetime.fromisoformat(first["depart"])
    minutes = (int(duration.total_seconds()) + 59) // 60
    times_note = "Live times." if is_live else "Scheduled times, not live."
    text = (
        f"{first['origin_label']} to {last['destination_label']}, stopping at "
        f"{', '.join(stop_names)}: leave {clock(first['depart'])}, "
        f"arrive {clock(last['arrive'])}, {minutes} min. {times_note}"
    )
    metadata = {
        **first,
        "destination_stop": last.get("destination_stop"),
        "destination_label": last["destination_label"],
        "destination_at": last["destination_at"],
        "arrive": last["arrive"],
        "transfers": sum(summary["transfers"] for summary in summaries),
        "deadline": last["deadline"],
        "live": is_live,
        "stops": stop_names,
    }
    rows: list[Row] = [("plan:summary", "plan", text, metadata, 0.0)]

    # 2. Number every leg in order, with a stop row where one part ends and the next begins
    leg_number = 0
    for index, part in enumerate(parts):
        for _, kind, leg_text, leg_metadata, distance in part[1:]:
            rows.append((f"plan:{leg_number}", kind, leg_text, leg_metadata, distance))
            leg_number += 1
        if index + 1 < len(parts):
            rows.append(render_stop(index + 1, summaries[index], summaries[index + 1]))
    return rows
