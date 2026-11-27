import clsx from 'clsx';
import Matches from './Matches';
import { useKept } from './kept';
import SearchBox from './SearchBox';
import { useFind } from './useFind';
import { useLive } from './useLive';
import { busKey } from '@/lib/buses';
import { BusFront } from 'lucide-react';
import SavedBusCard from './SavedBusCard';
import SavedStopCard from './SavedStopCard';
import { readSavedBuses } from '@/lib/pace';
import Empty from '@/components/layout/Empty';
import Failed from '@/components/layout/Failed';
import SectionHeading from '@/components/layout/SectionHeading';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { Bus, BusStop, Found, SavedBus, View } from '@/types/bus';

// Where Home's links go
interface HomeProps {
    onNavigate: (view: View) => void;
}

// The Buses tab: a search box, and the buses and stops saved here
function Home({ onNavigate }: HomeProps) {
    const [typed, setTyped] = useState('');
    const enterWaitingRef = useRef(false);
    const { found, isFailed: isSearchFailed, isCurrent } = useFind({ typed });
    const kept = useKept();
    const hasKept = kept.buses.length > 0 || kept.stops.length > 0;
    const isSearching = typed.trim() !== '';

    // Reads the saved ones' next times, again whenever the saved list changes
    const savedKey = hasKept ? JSON.stringify(kept) : null;
    const readSaved = useCallback(
        (signal: AbortSignal) => readSavedBuses(kept.buses, kept.stops, signal),
        [kept],
    );
    const saved = useLive({ key: savedKey, read: readSaved });

    // The last board read, without anything forgotten since, again when either changes
    const shown = useMemo(() => {
        const board = saved.data ?? saved.last;
        if (!hasKept || board === null) return null;
        const busKeys = new Set(kept.buses.map(busKey));
        const busCards = [];
        for (const bus of board.buses) {
            const key = busKey(bus);
            if (busKeys.has(key)) busCards.push({ key, bus });
        }
        return {
            stops: board.stops.filter((stopBoard) => kept.stops.includes(stopBoard.stop)),
            busCards,
        };
    }, [saved.data, saved.last, hasKept, kept]);
    const isStale = saved.isFailed && shown !== null;

    // The note over the matches: a failed search, or nothing found for the text typed
    const matchNote = useMemo(() => {
        if (isSearchFailed) return "Couldn't search right now";
        const isEmpty = found !== null && found.buses.length + found.stops.length === 0;
        if (isCurrent && isEmpty) return `No bus or stop matches “${typed.trim()}”`;
        return undefined;
    }, [isSearchFailed, isCurrent, found, typed]);

    // Opens the best of a search's matches
    const openBest = useCallback(
        (matches: Found) => {
            const [bus] = matches.buses;
            const [stop] = matches.stops;
            if (bus) onNavigate({ kind: 'route', route: bus.route });
            else if (stop) onNavigate({ kind: 'stop', stop: stop.stop });
        },
        [onNavigate],
    );

    // Keeps the text, and forgets an Enter that was waiting on the old text
    const handleType = useCallback((text: string) => {
        enterWaitingRef.current = false;
        setTyped(text);
    }, []);

    // Enter opens the best match, or waits for the search when it's still running
    const handlePickFirst = useCallback(() => {
        if (found !== null && isCurrent) openBest(found);
        else if (isSearching) enterWaitingRef.current = true;
    }, [found, isCurrent, isSearching, openBest]);

    // Opens the best match once the search an Enter waited on comes back
    useEffect(() => {
        if (!enterWaitingRef.current || !isCurrent || found === null) return;
        enterWaitingRef.current = false;
        openBest(found);
    }, [isCurrent, found, openBest]);

    // Opens a route from its search match
    const handleOpenBus = useCallback(
        (bus: Bus) => onNavigate({ kind: 'route', route: bus.route }),
        [onNavigate],
    );

    // Opens a stop from its search match or its saved card
    const handleOpenStop = useCallback(
        (stop: BusStop) => onNavigate({ kind: 'stop', stop: stop.stop }),
        [onNavigate],
    );

    // Opens a saved bus at its stop, in its direction
    const handleOpenSaved = useCallback(
        (bus: SavedBus) =>
            onNavigate({
                kind: 'route',
                stop: bus.stop,
                route: bus.route,
                direction: bus.direction,
            }),
        [onNavigate],
    );

    return (
        <div className="@container flex flex-col gap-3.5">
            <h1 className="text-board text-bright">Buses</h1>

            <div>
                <SearchBox typed={typed} onType={handleType} onPickFirst={handlePickFirst} />
                {isSearching && found !== null && (
                    <Matches
                        note={matchNote}
                        buses={found.buses}
                        stops={found.stops}
                        onOpenBus={handleOpenBus}
                        onOpenStop={handleOpenStop}
                    />
                )}
            </div>

            <div className={clsx('flex flex-col transition-opacity', isSearching && 'opacity-35')}>
                {!hasKept && (
                    <Empty
                        Icon={BusFront}
                        title="Buses and stops you save show up here"
                        note="Type a bus number to see where its buses are, or find your stop. Save either and the next bus shows here."
                    />
                )}
                {hasKept && shown === null && saved.isFailed && (
                    <Failed
                        said="Couldn't reach your buses"
                        retry={saved.retry}
                        className="px-1 pt-3.5"
                    />
                )}
                {hasKept && shown === null && !saved.isFailed && (
                    <p className="px-1 pt-3.5 text-row text-faint">Reading your buses…</p>
                )}
                {isStale && (
                    <Failed
                        said="Couldn't refresh your buses"
                        retry={saved.retry}
                        className="px-1 pb-3.5"
                    />
                )}
                {shown !== null && shown.busCards.length > 0 && (
                    <div>
                        <SectionHeading label="Buses" count={shown.busCards.length} />
                        <div className="grid grid-cols-1 gap-3 @2xl:grid-cols-2">
                            {shown.busCards.map(({ key, bus }) => (
                                <SavedBusCard
                                    key={key}
                                    bus={bus}
                                    onOpen={() => handleOpenSaved(bus)}
                                />
                            ))}
                        </div>
                    </div>
                )}
                {shown !== null && shown.stops.length > 0 && (
                    <div>
                        <SectionHeading label="Stops" count={shown.stops.length} />
                        <div className="grid grid-cols-1 items-start gap-3 @2xl:grid-cols-2">
                            {shown.stops.map((board) => (
                                <SavedStopCard
                                    key={board.stop}
                                    board={board}
                                    onOpen={() => handleOpenStop(board)}
                                />
                            ))}
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
}

export default Home;
