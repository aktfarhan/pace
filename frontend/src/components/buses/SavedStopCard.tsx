import clsx from 'clsx';
import Row from './Row';
import { useMemo } from 'react';
import { stopCaption } from '@/lib/buses';
import { PANEL, TAPPABLE } from './tints';
import type { StopBoard } from '@/types/bus';

// What SavedStopCard shows: one saved stop's board, and what tapping it opens
interface SavedStopCardProps {
    board: StopBoard;
    onOpen: () => void;
}

// Rows a saved stop shows
const SAVED_ROWS = 3;

// A saved stop: the soonest buses there
function SavedStopCard({ board, onOpen }: SavedStopCardProps) {
    const caption = stopCaption(board);

    // The soonest routes that still run today or tomorrow, again when the board changes
    const comingRows = useMemo(
        () =>
            board.rows
                .filter((row) => row.wait.next !== null || row.wait.first !== null)
                .slice(0, SAVED_ROWS),
        [board.rows],
    );

    return (
        <button
            type="button"
            onClick={onOpen}
            className={clsx(PANEL, TAPPABLE, 'flex flex-col gap-4 px-5 py-4.5')}
        >
            <span className="flex min-w-0 flex-col gap-1">
                <span className="truncate text-title text-bright">{board.name}</span>
                <span className="text-row text-hush">{caption}</span>
            </span>
            {comingRows.length > 0 ? (
                <span className="flex flex-col gap-3">
                    {comingRows.map((row) => (
                        <Row key={`${row.route}:${row.direction}`} row={row} />
                    ))}
                </span>
            ) : (
                <span className="text-row text-faint">No more buses here today</span>
            )}
        </button>
    );
}

export default SavedStopCard;
