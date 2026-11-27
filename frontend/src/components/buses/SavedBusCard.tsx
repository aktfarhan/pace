import clsx from 'clsx';
import Sign from './Sign';
import Minutes from './Minutes';
import { thenText } from '@/lib/buses';
import { PANEL, TAPPABLE } from './tints';
import type { SavedBus } from '@/types/bus';

// What SavedBusCard shows: one saved bus, and what tapping it opens
interface SavedBusCardProps {
    bus: SavedBus;
    onOpen: () => void;
}

// A saved bus: where you catch it and when
function SavedBusCard({ bus, onOpen }: SavedBusCardProps) {
    const { live: isLive, next, then, first } = bus.wait;
    const numberClass = clsx('text-soon tabular-nums', isLive ? 'text-bright' : 'text-hush');
    const thenLabel = then !== null ? thenText(then) : null;
    const doneLabel = first !== null ? 'First bus' : 'No more today';

    return (
        <button
            type="button"
            onClick={onOpen}
            className={clsx(PANEL, TAPPABLE, 'flex items-center gap-4 px-5 py-4.5')}
        >
            <Sign isBig number={bus.number} />
            <span className="flex min-w-0 flex-1 flex-col gap-1">
                <span className="truncate text-title text-bright">To {bus.toward}</span>
                <span className="truncate text-row text-hush">at {bus.stop_name}</span>
            </span>
            <span className="flex shrink-0 flex-col items-end gap-1">
                {next !== null ? (
                    <>
                        <span className="flex items-baseline gap-1.5">
                            <Minutes
                                minutes={next}
                                unitClass="text-row text-hush"
                                numberClass={numberClass}
                            />
                        </span>
                        {thenLabel !== null && (
                            <span className="text-row text-dim tabular-nums">{thenLabel}</span>
                        )}
                    </>
                ) : (
                    <>
                        <span className="text-row text-dim">{doneLabel}</span>
                        {first !== null && (
                            <span className="text-base text-hush tabular-nums">{first}</span>
                        )}
                    </>
                )}
            </span>
        </button>
    );
}

export default SavedBusCard;
