import clsx from 'clsx';
import Back from './Back';
import Sign from './Sign';
import Ribbon from './Ribbon';
import Pending from './Pending';
import PickStop from './PickStop';
import YourStop from './YourStop';
import { useLive } from './useLive';
import { readRoute } from '@/lib/pace';
import { useCallback, useMemo } from 'react';
import Failed from '@/components/layout/Failed';
import Segmented from '@/components/layout/Segmented';
import { MAX_KEPT, hasBus, toggleBus, useKept } from './kept';
import SectionHeading from '@/components/layout/SectionHeading';
import { directionLabels, routeSummary, stopParts } from '@/lib/buses';
import type { RouteStop, View } from '@/types/bus';

// What BusPage shows: a route, maybe one direction and your stop, and where its links go
interface BusPageProps {
    stop?: string;
    route: string;
    direction?: number;
    onNavigate: (view: View) => void;
}

// One bus's page: your stop's next bus, and every stop with the buses on it
function BusPage({ stop, route, direction, onNavigate }: BusPageProps) {
    const kept = useKept();
    const key = `${route}:${direction ?? ''}:${stop ?? ''}`;

    // Reads the page for the direction and stop asked for
    const readPage = useCallback(
        (signal: AbortSignal) => readRoute(route, { stop, direction }, signal),
        [route, stop, direction],
    );
    const { data, last, isFailed, retry } = useLive({ key, read: readPage });
    const page = data ?? last;
    const isWaiting = data === null;
    const isStale = isFailed && data !== null;
    const isFull = kept.buses.length >= MAX_KEPT;

    // What the page shows, worked out from the reading it has, again when that changes
    const shown = useMemo(() => {
        if (page === null) return null;

        // The direction shown, the other one, and the switch's labels
        const current = page.directions.find((way) => way.direction === page.direction);
        const opposite = page.directions.find((way) => way.direction !== page.direction);
        const labels = directionLabels(page.directions);
        const currentAt = current ? page.directions.indexOf(current) : 0;

        // The line's two ends
        const [firstCross] = stopParts(page.stops[0]?.name ?? '');
        const toward = current?.toward ?? '';
        const from = opposite?.toward ?? firstCross;

        // Your stop, from the same reading as its wait, and where it sits on the ribbon
        const yours = page.your_stop;
        const yourBus = yours ? { stop: yours.stop, route, direction: page.direction } : null;
        const pickedAt = yours
            ? page.stops.findIndex((lineStop) => lineStop.stop === yours.stop)
            : -1;

        // The note under the ribbon, when it has no buses to draw
        const idleNote = page.running ? null : 'No buses on the line right now.';
        const blindNote = page.buses === null ? "Can't see where the buses are right now." : null;

        return {
            from,
            yours,
            labels,
            toward,
            yourBus,
            summary: routeSummary(page),
            lineNote: idleNote ?? blindNote,
            pickable: [...page.stops, ...page.others],
            pickedIndex: pickedAt >= 0 ? pickedAt : null,
            ribbonBuses: page.running ? (page.buses ?? []) : [],
            currentLabel: labels[currentAt] ?? labels[0],
        };
    }, [page, route]);

    // Whether the bus at your stop is saved, again when the saved list changes
    const isSaved = useMemo(
        () => (shown?.yourBus ? hasBus(kept, shown.yourBus) : false),
        [kept, shown],
    );

    // Goes back to the Buses tab
    const handleBack = useCallback(() => onNavigate({ kind: 'home' }), [onNavigate]);

    // Picks your stop, keeping the direction shown
    const handlePick = useCallback(
        (chosen: RouteStop) => {
            if (page === null) return;
            onNavigate({ kind: 'route', stop: chosen.stop, route, direction: page.direction });
        },
        [page, route, onNavigate],
    );

    // Switches direction, keeping the stop asked for
    const handleDirection = useCallback(
        (label: string) => {
            if (page === null || shown === null) return;
            const chosen = page.directions[shown.labels.indexOf(label)];
            if (!chosen) return;
            onNavigate({ kind: 'route', stop, route, direction: chosen.direction });
        },
        [page, shown, stop, route, onNavigate],
    );

    // Clears your stop, keeping the direction
    const handleChange = useCallback(() => {
        if (page === null) return;
        onNavigate({ kind: 'route', route, direction: page.direction });
    }, [page, route, onNavigate]);

    // Saves or forgets the bus at your stop
    const handleToggle = useCallback(() => {
        if (shown?.yourBus) toggleBus(shown.yourBus);
    }, [shown]);

    if (page === null || shown === null || (isWaiting && isFailed)) {
        return <Pending noun="bus" isFailed={isFailed} onBack={handleBack} onRetry={retry} />;
    }

    return (
        <div
            aria-busy={isWaiting}
            className={clsx(
                'mx-auto flex w-full max-w-2xl flex-col gap-4 transition-opacity',
                isWaiting && 'opacity-70',
            )}
        >
            <Back onBack={handleBack} />
            <div className="flex items-center gap-4">
                <Sign isBig number={page.number} />
                <div className="flex min-w-0 flex-col gap-1">
                    <h1 className="text-page text-bright sm:text-page-wide">{page.name}</h1>
                    <span className="text-row text-hush">{shown.summary}</span>
                </div>
            </div>
            {isStale && <Failed said="Couldn't refresh this bus" retry={retry} />}

            {page.directions.length > 1 && (
                <div className="flex">
                    <Segmented
                        label="Direction"
                        value={shown.currentLabel}
                        options={shown.labels}
                        pick={handleDirection}
                    />
                </div>
            )}

            {shown.yours !== null && page.wait !== null ? (
                <YourStop
                    stop={shown.yours}
                    wait={page.wait}
                    isFull={isFull}
                    toward={shown.toward}
                    isSaved={isSaved}
                    onChange={handleChange}
                    onToggle={handleToggle}
                />
            ) : (
                <PickStop
                    key={page.direction}
                    stops={shown.pickable}
                    number={page.number}
                    onPick={handlePick}
                />
            )}

            <div>
                <SectionHeading label="Stops and buses" />
                <Ribbon
                    from={shown.from}
                    buses={shown.ribbonBuses}
                    stops={page.stops}
                    toward={shown.toward}
                    pickedIndex={shown.pickedIndex}
                    onPick={handlePick}
                />
                {shown.lineNote !== null && (
                    <p className="px-1 pt-2.5 text-row text-hush">{shown.lineNote}</p>
                )}
            </div>
        </div>
    );
}

export default BusPage;
