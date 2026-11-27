import clsx from 'clsx';
import Row from './Row';
import Back from './Back';
import Pending from './Pending';
import { PANEL } from './tints';
import { useLive } from './useLive';
import SaveButton from './SaveButton';
import { readBusStop } from '@/lib/pace';
import { useCallback, useMemo } from 'react';
import Failed from '@/components/layout/Failed';
import { stopCaption, stopFootnote } from '@/lib/buses';
import { MAX_KEPT, hasStop, toggleStop, useKept } from './kept';
import SectionHeading from '@/components/layout/SectionHeading';
import type { Departure, View } from '@/types/bus';

// What StopPage shows: one stop, and where its links go
interface StopPageProps {
    stop: string;
    onNavigate: (view: View) => void;
}

// A stop's page: every bus there, soonest first
function StopPage({ stop, onNavigate }: StopPageProps) {
    const kept = useKept();

    // Reads this stop's board
    const readBoard = useCallback((signal: AbortSignal) => readBusStop(stop, signal), [stop]);
    const { data: board, isFailed, retry } = useLive({ key: stop, read: readBoard });
    const isStale = isFailed && board !== null;
    const isSaved = hasStop(kept, stop);
    const isFull = kept.stops.length >= MAX_KEPT;

    // The line under the stop's name and the note under its buses, again when the board changes
    const caption = useMemo(() => (board ? stopCaption(board) : ''), [board]);
    const footnote = useMemo(() => (board ? stopFootnote(board.rows) : ''), [board]);

    // Goes back to the Buses tab
    const handleBack = useCallback(() => onNavigate({ kind: 'home' }), [onNavigate]);

    // Saves or forgets this stop
    const handleToggle = useCallback(() => toggleStop(stop), [stop]);

    // Opens a row's route at this stop, in the row's direction
    const handleOpenRow = useCallback(
        (row: Departure) =>
            onNavigate({ kind: 'route', stop, route: row.route, direction: row.direction }),
        [stop, onNavigate],
    );

    if (board === null) {
        return <Pending noun="stop" isFailed={isFailed} onBack={handleBack} onRetry={retry} />;
    }

    return (
        <div className="mx-auto flex w-full max-w-2xl flex-col gap-4">
            <Back onBack={handleBack} />
            <div className="flex items-start justify-between gap-4">
                <div className="flex min-w-0 flex-col gap-1">
                    <h1 className="text-page text-bright sm:text-page-wide">{board.name}</h1>
                    <span className="text-row text-hush">{caption}</span>
                </div>
                <SaveButton isFull={isFull} isSaved={isSaved} onToggle={handleToggle} />
            </div>
            {isStale && <Failed said="Couldn't refresh this stop" retry={retry} />}
            <div>
                <SectionHeading label="Next buses" />
                {board.rows.length > 0 ? (
                    <div className={clsx(PANEL, 'flex flex-col gap-4 px-5 py-5 sm:px-6')}>
                        {board.rows.map((row) => (
                            <Row
                                key={`${row.route}:${row.direction}`}
                                row={row}
                                onOpen={() => handleOpenRow(row)}
                            />
                        ))}
                    </div>
                ) : (
                    <p className="px-1 text-row text-faint">No buses stop here today</p>
                )}
                {board.rows.length > 0 && (
                    <p className="px-1 pt-3 text-row text-faint">{footnote}</p>
                )}
            </div>
        </div>
    );
}

export default StopPage;
