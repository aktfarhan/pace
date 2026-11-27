import type { Departure, Direction, KeptBus, RoutePage, RouteStop } from '@/types/bus';

// What a stop caption needs: the number on its sign, and its town when known
interface Captioned {
    code: string;
    town?: string;
}

// A stop name split at "@" or "opp": "Main St @ Elm St"
const STOP_PARTS = /^(.*?) (@|opp) (.*)$/;

/**
 * Builds the key that names a saved bus.
 *
 * @param bus - The route, direction and stop.
 * @returns "route:direction:stop".
 */
export function busKey(bus: KeptBus): string {
    return `${bus.route}:${bus.direction}:${bus.stop}`;
}

/**
 * Splits a stop's name into its cross street and its main street.
 *
 * @param name - The name ("Mass Ave @ Tremont St").
 * @returns [cross street, main street] (["Tremont St", "Mass Ave"]), the street empty when the name has no "@" or "opp".
 */
export function stopParts(name: string): [string, string] {
    const found = name.match(STOP_PARTS);
    if (found === null) return [name, ''];
    const [, street, joint, cross] = found;
    return [joint === 'opp' ? `opp ${cross}` : cross, street];
}

/**
 * Writes the line under a stop's name.
 *
 * @param stop - The stop's sign number and town.
 * @returns "Stop 87 · Boston", or "Stop 87" without a town.
 */
export function stopCaption(stop: Captioned): string {
    return stop.town ? `Stop ${stop.code} · ${stop.town}` : `Stop ${stop.code}`;
}

/**
 * Writes when the bus after the next one comes.
 *
 * @param minutes - Minutes until it comes.
 * @returns "then 12 min".
 */
export function thenText(minutes: number): string {
    return `then ${minutes} min`;
}

/**
 * Writes the line under a route's name: how often, how many out, or when they start.
 *
 * @param page - The bus page.
 * @returns The summary ("Every 14 min · 3 buses out now").
 */
export function routeSummary(page: RoutePage): string {
    if (!page.running && page.first_leaves !== null) {
        return `No buses now · first one leaves ${page.first_leaves}`;
    }
    if (!page.running) return 'No buses today';

    const parts = [];
    if (page.every !== null) parts.push(`Every ${page.every} min`);
    const outCount = page.buses?.length ?? 0;
    if (outCount === 1) parts.push('1 bus out now');
    if (outCount > 1) parts.push(`${outCount} buses out now`);
    return parts.join(' · ') || 'Running now';
}

/**
 * Names each way a route runs, told apart when both ends share a name.
 *
 * @param directions - The route's directions.
 * @returns One label per direction ("To Harvard"), or "Outbound" and "Inbound".
 */
export function directionLabels(directions: Direction[]): string[] {
    const named = directions.map((way) => `To ${way.toward}`);
    if (new Set(named).size === named.length) return named;
    return directions.map((way) => (way.direction === 0 ? 'Outbound' : 'Inbound'));
}

/**
 * Writes the note under a stop's buses: what brightness means, and which are the last today.
 *
 * @param rows - The stop's departures.
 * @returns The note.
 */
export function stopFootnote(rows: Departure[]): string {
    const lastNotes = [];
    for (const row of rows) {
        if (row.wait.last === null) continue;
        lastNotes.push(
            `The ${row.number} to ${row.toward} at ${row.wait.last} is the last one today.`,
        );
    }
    return [
        'Bright times are live from the MBTA, grey ones are from the timetable.',
        ...lastNotes,
    ].join(' ');
}

/**
 * Finds the stops on a line whose name or sign number holds every typed word.
 *
 * @param stops - The line's stops.
 * @param typed - What the rider typed.
 * @param most - How many to keep.
 * @returns The first matching stops, in line order.
 */
export function filterStops(stops: RouteStop[], typed: string, most: number): RouteStop[] {
    const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
    if (words.length === 0) return [];

    const filteredStops = [];
    for (const stop of stops) {
        const text = `${stop.name} ${stop.code}`.toLowerCase();
        if (!words.every((word) => text.includes(word))) continue;
        filteredStops.push(stop);
        if (filteredStops.length === most) break;
    }
    return filteredStops;
}
