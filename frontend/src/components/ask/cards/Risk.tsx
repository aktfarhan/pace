import clsx from 'clsx';
import { PILL, TONES } from '../tints';
import type { Level } from '@/types/answer';

// The pill each label wears
const PILLS: Record<Level, string> = {
    low: TONES.good,
    mid: TONES.warn,
    high: TONES.bad,
};

// The dot in front of it
const DOTS: Record<Level, string> = {
    low: 'bg-good',
    mid: 'bg-amber',
    high: 'bg-red',
};

interface RiskProps {
    risk: Level | null;
}

function Risk({ risk }: RiskProps) {
    if (risk === null) {
        return <span className={clsx(PILL, 'border-line text-dim')}>Risk —</span>;
    }

    return (
        <span className={clsx(PILL, 'inline-flex items-center gap-1.5', PILLS[risk])}>
            <span className={clsx('size-1.5 rounded-full', DOTS[risk])} aria-hidden="true" />
            {risk} risk
        </span>
    );
}

export default Risk;
