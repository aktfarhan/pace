import { tintOf } from '@/lib/lines';
import { ZONE, bostonDate } from '@/lib/boston';
import type { Access, StopLeg, TripCard, TimelineRow } from '@/types/answer';

// One slice of the trip bar
interface Segment {
    fill: string;
    share: number;
}

// A trip's step-free pill: its words, and whether it warns
interface AccessPill {
    label: string;
    isWarning: boolean;
}

const LEAVE_NOW_MINUTES = 5;

// Minutes of waiting before the wait means no service
const NO_SERVICE_MINUTES = 60;

// Minutes of a gap between legs gets its own row
const WAIT_ROW_MINUTES = 10;

// Formatter
const CLOCK = new Intl.DateTimeFormat('en-US', {
    timeZone: ZONE,
    hour: 'numeric',
    minute: '2-digit',
});

// Split time and meridiem
export function clockParts(iso: string) {
    const [time, meridiem] = CLOCK.format(new Date(iso)).split(/\s/);
    return { time, meridiem };
}

// For the time alone
export function clock(iso: string) {
    return clockParts(iso).time;
}

// The whole time
export function fullClock(iso: string) {
    const { time, meridiem } = clockParts(iso);
    return `${time} ${meridiem}`;
}

/**
 * Writes a one-way fare as riders read it.
 *
 * @param amount - Dollars.
 * @returns "$2.40", or "Free" for no charge.
 */
export function fareText(amount: number): string {
    return amount === 0 ? 'Free' : `$${amount.toFixed(2)}`;
}

/**
 * Names a trip's step-free status for its pill.
 *
 * @param access - The trip's access, when known.
 * @returns The label and whether it warns, or null when there's nothing to say.
 */
export function accessPill(access: Access | null): AccessPill | null {
    if (access === null) return null;
    if (access.step_free === false) return { label: 'Not step-free', isWarning: true };
    if (access.notes.length > 0) return { label: 'Access alert', isWarning: true };
    if (access.step_free) return { label: 'Step-free', isWarning: false };
    return null;
}

// Whole minutes between two times
export function minutesBetween(depart: string, arrive: string) {
    return Math.ceil((Date.parse(arrive) - Date.parse(depart)) / 60000);
}

/**
 * Lists every place a trip goes through, in order.
 *
 * @param card - The trip.
 * @returns The origin, each stop on the way, then the destination.
 */
export function placesOf(card: TripCard): string[] {
    const stops = card.legs.filter((leg): leg is StopLeg => leg.kind === 'stop');
    return [card.origin, ...stops.map((stop) => stop.destination), card.destination];
}

// The legs and the waits between them
export function segmentsOf(card: TripCard): Segment[] {
    const start = Date.parse(card.depart);
    const total = Date.parse(card.arrive) - start;

    const segments: Segment[] = [];
    let previousArrive = start;
    for (const leg of card.legs) {
        // A stop takes no ride, so the bar leaves it out
        if (leg.kind === 'stop') continue;
        const depart = Date.parse(leg.depart);
        const arrive = Date.parse(leg.arrive);

        // The wait before this leg is its own slice
        if (depart > previousArrive) {
            segments.push({ fill: 'bg-edge', share: ((depart - previousArrive) / total) * 100 });
        }

        const tint = leg.kind === 'ride' ? tintOf(leg.route_id) : null;
        const fill = tint === null ? 'bg-quiet' : tint.fill;
        segments.push({ fill, share: ((arrive - depart) / total) * 100 });
        previousArrive = arrive;
    }
    return segments;
}

/**
 * Finds when a timeline row starts.
 *
 * @param row - A leg, a stop, or a wait.
 * @returns When the rider gets to a stop, or when any other row leaves, ISO.
 */
export function startOf(row: TimelineRow): string {
    return row.kind === 'stop' ? row.arrive : row.depart;
}

// The legs in travel order, with the long waits listed
export function timelineOf(card: TripCard): TimelineRow[] {
    const rows: TimelineRow[] = [];
    let previous = null;
    for (const leg of card.legs) {
        // A stop starts when the rider gets there, so its wait comes after it, before the next leg
        const startsAt = startOf(leg);
        if (previous !== null) {
            const gap = Date.parse(startsAt) - Date.parse(previous.arrive);
            if (gap >= WAIT_ROW_MINUTES * 60000) {
                rows.push({
                    kind: 'wait',
                    station: previous.destination,
                    depart: previous.arrive,
                    arrive: startsAt,
                });
            }
        }
        rows.push(leg);
        previous = leg;
    }
    return rows;
}

// The weekday a service date lands on
function dayOf(serviceDate: string) {
    const day = new Date(`${serviceDate}T12:00:00`);
    return day.toLocaleDateString('en-US', { weekday: 'long' }).toUpperCase();
}

// Whether the service day is past today
function laterDay(serviceDate: string, now: number) {
    return serviceDate > bostonDate(now);
}

// The leave line
export function leaveOf(card: TripCard, now: number, timed = false) {
    // A boarded first ride ends the plan
    const ride = card.legs.find((leg) => leg.kind === 'ride');
    if (ride !== undefined && Date.parse(ride.depart) < now) {
        return { kind: 'departed', label: 'THIS TRIP', time: 'DEPARTED', unit: null };
    }

    const wait = (Date.parse(card.depart) - now) / 60000;
    if (wait <= LEAVE_NOW_MINUTES) {
        const minutes = minutesBetween(card.depart, card.arrive);
        return { kind: 'now', label: 'LEAVE NOW', time: `${minutes}`, unit: 'MIN' };
    }

    // Deadline plans show the latest time to leave, and the day if not today
    if (card.deadline !== null) {
        const day = laterDay(card.service_date, now) ? ` ${dayOf(card.service_date)}` : '';
        const { time, meridiem } = clockParts(card.depart);
        return { kind: 'by', label: `LEAVE BY${day}`, time, unit: meridiem };
    }

    // Plans for another day show that day
    if (laterDay(card.service_date, now)) {
        const { time, meridiem } = clockParts(card.depart);
        return { kind: 'day', label: dayOf(card.service_date), time, unit: meridiem };
    }

    // Under an hour, show leave in minutes
    if (wait <= NO_SERVICE_MINUTES) {
        return { kind: 'in', label: 'LEAVE IN', time: `${Math.ceil(wait)}`, unit: 'MIN' };
    }

    // A trip asked for later today shows its time
    if (timed) {
        const { time, meridiem } = clockParts(card.depart);
        return { kind: 'at', label: 'LEAVE AT', time, unit: meridiem };
    }

    // Over an hour, nothing is running
    return { kind: 'none', label: 'RIGHT NOW', time: 'NO SERVICE', unit: null };
}
