import clsx from 'clsx';
import Live from './Live';
import Minutes from './Minutes';
import { PANEL } from './tints';
import SaveButton from './SaveButton';
import { thenText } from '@/lib/buses';
import type { RouteStop, Wait } from '@/types/bus';

// What YourStop shows: your stop, its wait, where the bus goes, and the save and change actions
interface YourStopProps {
    stop: RouteStop;
    wait: Wait;
    isFull: boolean;
    toward: string;
    isSaved: boolean;
    onChange: () => void;
    onToggle: () => void;
}

// Your stop on this bus: the next one, big, and one save button
function YourStop({ stop, wait, isFull, toward, isSaved, onChange, onToggle }: YourStopProps) {
    const { last, live: isLive, next, then, first } = wait;
    const [clock, half] = (first ?? '').split(' ');
    const heading = last !== null ? 'Last bus today' : 'Next bus';
    const thenLabel = then !== null ? thenText(then) : null;
    const numberClass = clsx(
        'text-depart tabular-nums',
        isLive ? 'text-accent text-shadow-halo' : 'text-soft',
    );

    return (
        <div className={clsx(PANEL, 'flex flex-col gap-5 px-5 py-5 sm:px-6')}>
            <div className="flex items-start justify-between gap-3">
                <div className="flex min-w-0 flex-col gap-1">
                    <span className="text-row text-hush">Your stop</span>
                    <span className="text-title text-bright">{stop.name}</span>
                </div>
                <SaveButton isFull={isFull} isSaved={isSaved} onToggle={onToggle} />
            </div>

            {next !== null && (
                <div className="flex flex-col gap-1">
                    <span className="flex items-center gap-1.5 text-row text-dim">
                        {heading} {isLive && <Live />}
                    </span>
                    <span className="flex flex-wrap items-baseline gap-x-2">
                        <Minutes
                            minutes={next}
                            unitClass="text-depart-unit text-soft"
                            numberClass={numberClass}
                        />
                        {thenLabel !== null && (
                            <span className="ml-3 text-lead text-hush tabular-nums">
                                {thenLabel}
                            </span>
                        )}
                    </span>
                </div>
            )}
            {next === null && first !== null && (
                <div className="flex flex-col gap-1">
                    <span className="text-row text-dim">First bus</span>
                    <span className="flex items-baseline gap-2">
                        <span className="text-depart text-soft tabular-nums">{clock}</span>
                        <span className="text-depart-unit text-hush">{half}</span>
                    </span>
                </div>
            )}
            {next === null && first === null && (
                <span className="text-branch text-soft">No more buses here today</span>
            )}

            <span className="-mt-1 text-row text-faint">
                Stop {stop.code} · toward {toward} ·{' '}
                <button
                    type="button"
                    onClick={onChange}
                    className="cursor-pointer text-hush underline decoration-faint underline-offset-3 transition-colors ease-out hover:text-cream"
                >
                    Change
                </button>
            </span>
        </div>
    );
}

export default YourStop;
