import clsx from 'clsx';
import { filterStops } from '@/lib/buses';
import { MapPin, Search } from 'lucide-react';
import { FIELD, FIELD_TEXT, PANEL } from './tints';
import { useCallback, useMemo, useState } from 'react';
import type { RouteStop } from '@/types/bus';
import type { ChangeEvent, KeyboardEvent } from 'react';

// What PickStop is given: the stops to pick from, the route number, and what picking does
interface PickStopProps {
    stops: RouteStop[];
    number: string;
    onPick: (stop: RouteStop) => void;
}

// Stops listed for a search
const MOST_LISTED = 5;

// A row in the list
const ROW =
    'flex w-full cursor-pointer items-center gap-3 rounded-row px-1 py-1.5 text-left text-base transition-colors ease-out hover:bg-white/4';

// Asks which stop is yours
function PickStop({ stops, number, onPick }: PickStopProps) {
    const [typed, setTyped] = useState('');
    const trimmed = typed.trim();

    // Stops whose name or sign number holds every typed word, again when either changes
    const filteredStops = useMemo(() => filterStops(stops, typed, MOST_LISTED), [stops, typed]);

    // Each match with its key: a loop route lists a stop twice, so keys add its place
    const matchRows = useMemo(
        () => filteredStops.map((stop, index) => ({ key: `${stop.stop}:${index}`, stop })),
        [filteredStops],
    );

    // Keeps what's typed
    const handleChange = useCallback(
        (event: ChangeEvent<HTMLInputElement>) => setTyped(event.target.value),
        [],
    );

    // Enter picks the first match, Escape clears the box
    const handleKeyDown = useCallback(
        (event: KeyboardEvent<HTMLInputElement>) => {
            const [firstMatch] = filteredStops;
            if (event.key === 'Enter' && firstMatch) onPick(firstMatch);
            if (event.key === 'Escape') setTyped('');
        },
        [filteredStops, onPick],
    );

    return (
        <div className={clsx(PANEL, 'flex flex-col gap-4 px-5 py-5 sm:px-6')}>
            <div className="flex flex-col gap-1">
                <span className="text-title text-bright">Which stop is yours?</span>
                <span className="text-row text-hush">
                    Pick it once and the next bus shows here.
                </span>
            </div>
            <div className={FIELD}>
                <Search size={16} strokeWidth={2} className="shrink-0 text-faint" />
                <input
                    value={typed}
                    onChange={handleChange}
                    onKeyDown={handleKeyDown}
                    aria-label={`Find a stop on the ${number}`}
                    placeholder="Find your stop"
                    autoComplete="off"
                    className={clsx(FIELD_TEXT, 'placeholder:text-quiet')}
                />
            </div>

            {trimmed !== '' && (
                <div className="-my-1.5 flex flex-col">
                    {matchRows.map(({ key, stop }) => (
                        <button
                            type="button"
                            key={key}
                            onClick={() => onPick(stop)}
                            className={ROW}
                        >
                            <MapPin size={16} strokeWidth={2} className="shrink-0 text-hush" />
                            <span className="min-w-0 flex-1 truncate text-soft">{stop.name}</span>
                            <span className="shrink-0 text-row text-faint">Stop {stop.code}</span>
                        </button>
                    ))}
                    {matchRows.length === 0 && (
                        <span className="px-1 py-1.5 text-row text-faint">
                            No stop on the {number} matches “{trimmed}”
                        </span>
                    )}
                </div>
            )}
        </div>
    );
}

export default PickStop;
