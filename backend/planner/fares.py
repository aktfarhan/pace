"""Price a planned trip from the MBTA's published fare rules, as a CharlieCard pays."""

from datetime import datetime
from functools import lru_cache
from typing import TypedDict

from backend.planner.timetable import gtfs_stamp, load_stops, read_table

# Fare media ids, most preferred first: a CharlieCard where it has its own price
MEDIA_ORDER = ("charliecard", "contactless_credit_debit", "credit_debit", "cash", "mticket")

# Leg group endings by fare medium: a CharlieCard or free ride, then cash-only networks
MEDIA_TIERS = (("_smartcard", "_free"), ("_cash",))

# Leg group endings, most preferred first within a tier
GROUP_ORDER = (("_smartcard",), ("_free",), ("_cash",))

# The fare medium the price is for, as riders read it
MEDIUM_NAME = "CharlieCard"

# A transfer that adds the transfer product's price, or nothing without one
PAY_TRANSFER = "0"

# A transfer count that allows any number of transfers
ANY_COUNT = -1

# A transfer after which the rider keeps holding the fare they had
KEEPS_HELD = "1"


class LegRule(TypedDict):
    """One fare_leg_rules row: what one ride costs on a network between two areas."""

    group: str  # leg_group_id
    from_area: str  # from_area_id, empty for any area
    to_area: str  # to_area_id, empty for any area
    product: str  # fare_product_id


class TransferRule(TypedDict):
    """One fare_transfer_rules row: what moving from one leg group to another costs."""

    count: int | None  # transfer_count, None when the groups differ
    limit: int | None  # duration_limit in seconds, None for no limit
    kind: str  # fare_transfer_type
    product: str  # fare_product_id charged for the transfer, empty for free
    held: str  # filter_fare_product_id the rider must hold, empty for any
    keeps: bool  # fare_product_behavior: whether the rider keeps the fare they held


class JoinRule(TypedDict):
    """One fare_leg_join_rules row: two rides priced as one when they meet here."""

    from_stop: str  # from_stop_id, empty for any stop
    to_stop: str  # to_stop_id, empty for any stop


class Ride(TypedDict):
    """One ride to price."""

    depart: str  # When it leaves, ISO
    route_id: str  # Its route
    board_stop: str  # Where the rider gets on
    alight_stop: str  # Where the rider gets off


class Fare(TypedDict):
    """What a trip costs."""

    media: str  # The fare medium the price is for
    amount: float  # Dollars, one way


class Chain(TypedDict):
    """The fare a rider holds while transferring."""

    held: str  # The product the rider counts as holding
    group: str  # The leg group of the last ride
    start: datetime  # When the first ride of the chain left
    repeats: int  # Transfers so far within the same leg group


@lru_cache(maxsize=1)
def load_networks(scraped_at: float) -> dict[str, str]:
    """Loads which fare network each route belongs to.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        route_id -> network_id.
    """
    return {row["route_id"]: row["network_id"] for row in read_table("routes.txt")}


@lru_cache(maxsize=1)
def load_products(scraped_at: float) -> dict[str, float]:
    """Loads each fare product's price in the most preferred medium it has.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        fare_product_id -> dollars.
    """
    ranked: dict[str, tuple[int, float]] = {}
    for row in read_table("fare_products.txt"):
        product_id = row["fare_product_id"]
        media = row["fare_media_id"]
        rank = MEDIA_ORDER.index(media) if media in MEDIA_ORDER else len(MEDIA_ORDER)
        best = ranked.get(product_id)
        if best is not None:
            best_rank, _ = best
            if best_rank <= rank:
                continue
        ranked[product_id] = (rank, float(row["amount"]))
    return {product_id: amount for product_id, (_, amount) in ranked.items()}


@lru_cache(maxsize=1)
def load_leg_rules(scraped_at: float) -> dict[str, list[LegRule]]:
    """Loads the rules that price a first ride, by network.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        network_id -> its rules, skipping ones that only apply after a transfer.
    """
    rules: dict[str, list[LegRule]] = {}
    for row in read_table("fare_leg_rules.txt"):
        if row["transfer_only"] == "1":
            continue
        rules.setdefault(row["network_id"], []).append(
            LegRule(
                group=row["leg_group_id"],
                from_area=row["from_area_id"],
                to_area=row["to_area_id"],
                product=row["fare_product_id"],
            )
        )
    return rules


@lru_cache(maxsize=1)
def load_stop_areas(scraped_at: float) -> dict[str, set[str]]:
    """Loads the fare areas each stop sits in.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        stop_id -> its area ids.
    """
    areas: dict[str, set[str]] = {}
    for row in read_table("stop_areas.txt"):
        areas.setdefault(row["stop_id"], set()).add(row["area_id"])
    return areas


@lru_cache(maxsize=1)
def load_transfer_rules(scraped_at: float) -> dict[tuple[str, str], list[TransferRule]]:
    """Loads what each move between leg groups costs.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        (from leg group, to leg group) -> its rules.
    """
    rules: dict[tuple[str, str], list[TransferRule]] = {}
    for row in read_table("fare_transfer_rules.txt"):
        key = (row["from_leg_group_id"], row["to_leg_group_id"])
        rules.setdefault(key, []).append(
            TransferRule(
                count=int(row["transfer_count"]) if row["transfer_count"] else None,
                limit=int(row["duration_limit"]) if row["duration_limit"] else None,
                kind=row["fare_transfer_type"],
                product=row["fare_product_id"],
                held=row["filter_fare_product_id"],
                keeps=row["fare_product_behavior"] == KEEPS_HELD,
            )
        )
    return rules


@lru_cache(maxsize=1)
def load_join_rules(scraped_at: float) -> dict[tuple[str, str], list[JoinRule]]:
    """Loads which back-to-back rides count as one ride.

    Args:
        scraped_at: When the tables were scraped.

    Returns:
        (from network, to network) -> where rides between them join.
    """
    rules: dict[tuple[str, str], list[JoinRule]] = {}
    for row in read_table("fare_leg_join_rules.txt"):
        key = (row["from_network_id"], row["to_network_id"])
        rules.setdefault(key, []).append(
            JoinRule(from_stop=row["from_stop_id"], to_stop=row["to_stop_id"])
        )
    return rules


def areas_of(stop: str, scraped_at: float) -> set[str]:
    """Reads the fare areas a stop sits in, counting its station's.

    Args:
        stop: The platform or stop id.
        scraped_at: When the tables were scraped.

    Returns:
        Its area ids.
    """
    areas = load_stop_areas(scraped_at)
    _, _, parents, _ = load_stops(scraped_at)
    station = parents.get(stop, "")
    return areas.get(stop, set()) | areas.get(station, set())


def suffix_rank(group: str, tiers: tuple[tuple[str, ...], ...]) -> int:
    """Ranks a leg group by the first tier whose endings its name ends with.

    Args:
        group: The leg group id.
        tiers: Name endings, most preferred tier first.

    Returns:
        The tier's place, or one past the last tier when none match.
    """
    for rank, endings in enumerate(tiers):
        if group.endswith(endings):
            return rank
    return len(tiers)


def rule_rank(rule: LegRule) -> tuple[int, int, int, str]:
    """Ranks a matching leg rule: the fare medium, then named areas over empty ones.

    Args:
        rule: The rule.

    Returns:
        A sort key, lowest best.
    """
    group = rule["group"]
    named_area_count = sum(1 for area in (rule["from_area"], rule["to_area"]) if area)
    return (
        suffix_rank(group, MEDIA_TIERS),
        -named_area_count,
        suffix_rank(group, GROUP_ORDER),
        group,
    )


def leg_rule(ride: Ride, scraped_at: float) -> LegRule | None:
    """Finds the rule that prices one ride: a CharlieCard first, then the most specific match.

    Args:
        ride: The ride.
        scraped_at: When the tables were scraped.

    Returns:
        The rule, or None when no rule covers the ride.
    """
    network = load_networks(scraped_at).get(ride["route_id"])
    if network is None:
        return None
    from_areas = areas_of(ride["board_stop"], scraped_at)
    to_areas = areas_of(ride["alight_stop"], scraped_at)

    # Keep the rules whose areas fit the ride, an empty area fitting any
    matches = []
    for rule in load_leg_rules(scraped_at).get(network, []):
        if rule["from_area"] and rule["from_area"] not in from_areas:
            continue
        if rule["to_area"] and rule["to_area"] not in to_areas:
            continue
        matches.append(rule)
    if not matches:
        return None
    return min(matches, key=rule_rank)


def join_applies(join: JoinRule, last: Ride, ride: Ride) -> bool:
    """Checks whether a join rule covers the stops where two rides meet.

    Args:
        join: The rule.
        last: The ride before.
        ride: The ride after.

    Returns:
        Whether the two rides count as one.
    """
    if join["from_stop"] and join["from_stop"] != last["alight_stop"]:
        return False
    return not join["to_stop"] or join["to_stop"] == ride["board_stop"]


def joined_rides(rides: list[Ride], scraped_at: float) -> list[Ride]:
    """Merges back-to-back rides the fare rules price as one ride.

    Args:
        rides: The rides, in order.
        scraped_at: When the tables were scraped.

    Returns:
        The rides to price, each joined run as one ride from its first stop to its last.
    """
    networks = load_networks(scraped_at)
    joins = load_join_rules(scraped_at)
    merged: list[Ride] = []
    for ride in rides:
        if not merged:
            merged.append(ride)
            continue
        last = merged[-1]
        key = (networks.get(last["route_id"], ""), networks.get(ride["route_id"], ""))
        is_joined = any(join_applies(join, last, ride) for join in joins.get(key, []))
        if not is_joined:
            merged.append(ride)
            continue

        # Extend the last ride to this ride's alight stop
        merged[-1] = Ride(
            depart=last["depart"],
            route_id=last["route_id"],
            board_stop=last["board_stop"],
            alight_stop=ride["alight_stop"],
        )
    return merged


def transfer_rule(
    chain: Chain, rule: LegRule, depart: datetime, scraped_at: float
) -> TransferRule | None:
    """Finds the transfer that carries a chain onto the next ride, when one applies.

    Args:
        chain: The fare held so far.
        rule: The next ride's leg rule.
        depart: When the next ride leaves.
        scraped_at: When the tables were scraped.

    Returns:
        The transfer, or None when the next ride needs a new fare.
    """
    key = (chain["group"], rule["group"])
    is_repeat = chain["group"] == rule["group"]
    elapsed = (depart - chain["start"]).total_seconds()
    for transfer in load_transfer_rules(scraped_at).get(key, []):
        is_paid_kind = transfer["kind"] == PAY_TRANSFER
        is_held = not transfer["held"] or transfer["held"] == chain["held"]
        is_expired = transfer["limit"] is not None and elapsed > transfer["limit"]
        is_capped = is_repeat and transfer["count"] not in (ANY_COUNT, None)
        is_out_of_repeats = is_capped and chain["repeats"] >= transfer["count"]
        if is_paid_kind and is_held and not is_expired and not is_out_of_repeats:
            return transfer
    return None


def price_rides(rides: list[Ride], scraped_at: float) -> float | None:
    """Adds up a trip's rides as one CharlieCard pays them, with transfer discounts.

    Args:
        rides: The rides, in order.
        scraped_at: When the tables were scraped.

    Returns:
        Dollars, or None when a ride isn't covered.
    """
    products = load_products(scraped_at)
    total = 0.0
    chain: Chain | None = None
    for ride in joined_rides(rides, scraped_at):
        rule = leg_rule(ride, scraped_at)
        if rule is None or rule["product"] not in products:
            return None
        depart = datetime.fromisoformat(ride["depart"])
        transfer = transfer_rule(chain, rule, depart, scraped_at) if chain else None

        # Start a new fare when no transfer carries the chain on
        if chain is None or transfer is None:
            total += products[rule["product"]]
            chain = Chain(held=rule["product"], group=rule["group"], start=depart, repeats=0)
            continue

        # Pay the transfer, an empty product being free, then hold what it leaves the rider with
        total += products.get(transfer["product"], 0.0)
        is_repeat = chain["group"] == rule["group"]
        chain = Chain(
            held=chain["held"] if transfer["keeps"] else rule["product"],
            group=rule["group"],
            start=chain["start"],
            repeats=chain["repeats"] + 1 if is_repeat else 0,
        )
    return total


def trip_fare(rides: list[Ride]) -> Fare | None:
    """Prices a trip's rides as one CharlieCard pays them, with transfer discounts.

    Args:
        rides: The rides, in order.

    Returns:
        The fare, or None when a ride isn't covered or the fare tables are missing.
    """
    if not rides:
        return None

    # 1. Price the rides, or return no fare when the fare tables are missing
    try:
        total = price_rides(rides, gtfs_stamp())
    except FileNotFoundError:
        return None

    # 2. Return the total, rounded to cents
    if total is None:
        return None
    return Fare(media=MEDIUM_NAME, amount=round(total, 2))
