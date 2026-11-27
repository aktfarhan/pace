import clsx from 'clsx';
import Sign from './Sign';
import Minutes from './Minutes';
import { thenText } from '@/lib/buses';
import type { Departure } from '@/types/bus';

// What Row shows: one departure, and what tapping it opens when it opens anything
interface RowProps {
    row: Departure;
    onOpen?: () => void;
}

// The row's layout, tappable or not
const ROW = 'flex w-full items-center gap-3.5 text-left';

// One bus at a stop: number, where to, when, and the one after
function Row({ row, onOpen }: RowProps) {
    const { live: isLive, next, then, first } = row.wait;
    const numberClass = clsx('text-lead font-semibold', isLive ? 'text-bright' : 'text-hush');
    const thenLabel = then !== null ? thenText(then) : '';
    const doneLabel = first !== null ? `First ${first}` : 'Done today';

    const content = (
        <>
            <Sign number={row.number} />
            <span className="min-w-0 flex-1 truncate text-lead text-cream">{row.toward}</span>
            {next !== null ? (
                <>
                    <span className="flex items-baseline gap-1.5 tabular-nums">
                        <Minutes
                            minutes={next}
                            unitClass="text-row text-hush"
                            numberClass={numberClass}
                        />
                    </span>
                    <span className="w-20 shrink-0 text-right text-row text-dim tabular-nums">
                        {thenLabel}
                    </span>
                </>
            ) : (
                <span className="shrink-0 text-right text-row text-faint tabular-nums">
                    {doneLabel}
                </span>
            )}
        </>
    );

    if (!onOpen) return <span className={ROW}>{content}</span>;
    return (
        <button
            type="button"
            onClick={onOpen}
            className={clsx(
                ROW,
                'cursor-pointer rounded-row transition-opacity ease-out hover:opacity-80',
            )}
        >
            {content}
        </button>
    );
}

export default Row;
