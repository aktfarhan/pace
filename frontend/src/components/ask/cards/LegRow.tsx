import clsx from 'clsx';
import { tintOf } from '@/lib/lines';
import { UNTINTED } from '@/components/layout/tints';
import { clock, startOf, minutesBetween } from '@/lib/trip';
import { Bus, Clock, MapPin, SportShoe, TrainFront } from 'lucide-react';
import type { TimelineRow } from '@/types/answer';

interface LegRowProps {
    leg: TimelineRow;
    bright: boolean;
}

function LegRow({ leg, bright }: LegRowProps) {
    const tint = leg.kind === 'ride' ? tintOf(leg.route_id) : null;

    // The icon for this leg
    let Icon = TrainFront;
    if (leg.kind === 'wait') {
        Icon = Clock;
    } else if (leg.kind === 'stop') {
        Icon = MapPin;
    } else if (leg.kind !== 'ride') {
        Icon = SportShoe;
    } else if (tint?.id === 'Bus') {
        Icon = Bus;
    }

    // A stop shows when the rider gets there, every other leg when it leaves
    const startClock = clock(startOf(leg));

    // The right column: a stop's tag, or how long the leg takes
    const isStop = leg.kind === 'stop';
    const tag = isStop ? 'Stop' : `${minutesBetween(leg.depart, leg.arrive)} MIN`;

    // Rendering each leg
    let label;
    if (leg.kind === 'wait') {
        label = `Wait at ${leg.station}`;
    } else if (leg.kind === 'stop') {
        label = <span className="font-semibold">Stop at {leg.destination}</span>;
    } else if (leg.kind !== 'ride') {
        label = leg.transfer ? `Transfer at ${leg.destination}` : `Walk to ${leg.destination}`;
    } else {
        label = (
            <>
                <span className={clsx('font-semibold', tint === null ? 'text-cream' : tint.text)}>
                    {leg.label}
                </span>
                <span className="font-normal text-dim"> to </span>
                {leg.destination}
            </>
        );
    }

    return (
        <div className="flex items-center gap-3 border-t border-seam px-0.5 py-2.75 first:border-t-0">
            <span
                className={clsx(
                    'w-11 shrink-0 font-mono text-clock tabular-nums',
                    bright ? 'font-strong text-accent' : 'font-medium text-hush',
                )}
            >
                {startClock}
            </span>
            <span
                className={clsx(
                    'grid size-7 shrink-0 place-items-center rounded-mark border',
                    tint === null ? UNTINTED : tint.tile,
                )}
            >
                <Icon size={14} strokeWidth={1.9} />
            </span>
            <span className="min-w-0 flex-1 truncate text-row font-medium text-cream">{label}</span>
            <span
                className={clsx(
                    'w-19 shrink-0 text-right font-mono',
                    isStop
                        ? 'text-tag text-green uppercase'
                        : 'text-clock font-semibold text-cream tabular-nums',
                )}
            >
                {tag}
            </span>
        </div>
    );
}

export default LegRow;
