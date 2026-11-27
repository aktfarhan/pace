import { busKey } from '@/lib/buses';
import { useSyncExternalStore } from 'react';
import { readStored, writeStored } from '@/lib/prefs';
import type { KeptBus } from '@/types/bus';

// The buses and stops saved on this device
export interface Kept {
    buses: KeptBus[];
    stops: string[];
}

// Storage keys for the buses and stops saved on this device
const BUSES_KEY = 'pace.buses';
const STOPS_KEY = 'pace.stops';

// The event a save sends
const KEPT_EVENT = 'pace:buses';

// Most buses, and most stops, a device saves: as many as the server reads at once
export const MAX_KEPT = 12;

// A route or stop id the server takes
const ID_PATTERN = /^[\w-]{1,40}$/;

// The saved lists, read once and kept in step
let kept = readKept();

// Reads one stored list, empty when missing or unreadable
function readList(key: string): unknown[] {
    try {
        const list: unknown = JSON.parse(readStored(key) ?? '[]');
        return Array.isArray(list) ? list : [];
    } catch (error) {
        console.error(error);
        return [];
    }
}

// Whether a stored entry is an id the server takes
function isId(entry: unknown): entry is string {
    return typeof entry === 'string' && ID_PATTERN.test(entry);
}

// Whether a stored entry is a saved bus written right
function isKeptBus(entry: unknown): entry is KeptBus {
    if (typeof entry !== 'object' || entry === null) return false;
    const { stop, route, direction } = entry as Record<string, unknown>;
    return isId(stop) && isId(route) && (direction === 0 || direction === 1);
}

// Reads both saved lists, keeping only entries written right
function readKept(): Kept {
    return {
        buses: readList(BUSES_KEY).filter(isKeptBus).slice(0, MAX_KEPT),
        stops: readList(STOPS_KEY).filter(isId).slice(0, MAX_KEPT),
    };
}

// Saves both lists and tells every listener
function writeKept(buses: KeptBus[], stops: string[]) {
    kept = { buses, stops };
    writeStored(BUSES_KEY, buses.length ? JSON.stringify(buses) : null);
    writeStored(STOPS_KEY, stops.length ? JSON.stringify(stops) : null);
    window.dispatchEvent(new Event(KEPT_EVENT));
}

/**
 * Checks whether a bus at a stop is saved.
 *
 * @param saved - The saved lists.
 * @param bus - The route, direction and stop.
 * @returns Whether it's saved.
 */
export function hasBus(saved: Kept, bus: KeptBus): boolean {
    const key = busKey(bus);
    return saved.buses.some((savedBus) => busKey(savedBus) === key);
}

/**
 * Checks whether a stop is saved.
 *
 * @param saved - The saved lists.
 * @param stop - The stop.
 * @returns Whether it's saved.
 */
export function hasStop(saved: Kept, stop: string): boolean {
    return saved.stops.includes(stop);
}

/**
 * Saves a bus at a stop, or forgets it when already saved. Does nothing when the list is full.
 *
 * @param bus - The route, direction and stop.
 */
export function toggleBus(bus: KeptBus): void {
    const key = busKey(bus);
    if (hasBus(kept, bus)) {
        writeKept(
            kept.buses.filter((savedBus) => busKey(savedBus) !== key),
            kept.stops,
        );
        return;
    }
    if (kept.buses.length >= MAX_KEPT) return;
    writeKept([...kept.buses, bus], kept.stops);
}

/**
 * Saves a stop, or forgets it when already saved. Does nothing when the list is full.
 *
 * @param stop - The stop.
 */
export function toggleStop(stop: string): void {
    if (hasStop(kept, stop)) {
        writeKept(
            kept.buses,
            kept.stops.filter((savedStop) => savedStop !== stop),
        );
        return;
    }
    if (kept.stops.length >= MAX_KEPT) return;
    writeKept(kept.buses, [...kept.stops, stop]);
}

// Hears saves here and in other tabs
function listen(heard: () => void) {
    const reread = (event: StorageEvent) => {
        if (event.key !== BUSES_KEY && event.key !== STOPS_KEY) return;
        kept = readKept();
        heard();
    };
    window.addEventListener(KEPT_EVENT, heard);
    window.addEventListener('storage', reread);
    return () => {
        window.removeEventListener(KEPT_EVENT, heard);
        window.removeEventListener('storage', reread);
    };
}

// Reads the saved lists, kept current across saves here and in other tabs
export function useKept() {
    return useSyncExternalStore(listen, () => kept);
}
