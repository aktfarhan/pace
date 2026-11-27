import clsx from 'clsx';
import Sign from './Sign';
import { useMemo } from 'react';
import { PANEL } from './tints';
import MatchGroup from './MatchGroup';
import { Signpost } from 'lucide-react';
import { stopCaption } from '@/lib/buses';
import type { Bus, BusStop } from '@/types/bus';

// What Matches lists: a note, the routes and stops found, and what opening each does
interface MatchesProps {
    note?: string;
    buses: Bus[];
    stops: BusStop[];
    onOpenBus: (bus: Bus) => void;
    onOpenStop: (stop: BusStop) => void;
}

// A row in the list
const ROW =
    'flex w-full cursor-pointer items-center gap-3.5 rounded-row px-3.5 py-2.5 text-left transition-colors ease-out hover:bg-white/4';

// The routes and stops under the search box, best first
function Matches({ note, buses, stops, onOpenBus, onOpenStop }: MatchesProps) {
    // Each stop with the line under its name, again when the stops change
    const stopRows = useMemo(
        () => stops.map((stop) => ({ stop, caption: stopCaption(stop) })),
        [stops],
    );

    return (
        <div className={clsx(PANEL, 'mt-2 flex flex-col p-1.5 shadow-float')}>
            {note !== undefined && <span className="px-3.5 py-2.5 text-row text-hush">{note}</span>}
            {buses.length > 0 && (
                <MatchGroup label="Buses">
                    {buses.map((bus) => (
                        <button
                            type="button"
                            key={bus.route}
                            onClick={() => onOpenBus(bus)}
                            className={ROW}
                        >
                            <Sign number={bus.number} />
                            <span className="min-w-0 flex-1 truncate text-base text-cream">
                                {bus.name}
                            </span>
                        </button>
                    ))}
                </MatchGroup>
            )}
            {stopRows.length > 0 && (
                <MatchGroup label="Stops" hasDivider={buses.length > 0}>
                    {stopRows.map(({ stop, caption }) => (
                        <button
                            type="button"
                            key={stop.stop}
                            onClick={() => onOpenStop(stop)}
                            className={ROW}
                        >
                            <span className="grid h-8 min-w-11 shrink-0 place-items-center text-hush">
                                <Signpost size={17} strokeWidth={1.8} />
                            </span>
                            <span className="flex min-w-0 flex-1 flex-col">
                                <span className="truncate text-base text-cream">{stop.name}</span>
                                <span className="truncate text-row text-hush">{caption}</span>
                            </span>
                        </button>
                    ))}
                </MatchGroup>
            )}
        </div>
    );
}

export default Matches;
