import Risk from './Risk';
import Chance from './Chance';
import StepFree from './StepFree';
import { useNow } from '@/hooks/useNow';
import { fareText, fullClock, leaveOf } from '@/lib/trip';
import type { Level, TripCard } from '@/types/answer';

const META = 'font-mono text-meta whitespace-nowrap text-dim uppercase tabular-nums';

// Each fact has a dot in the gap before it
const FACT = `${META} relative before:absolute before:inset-y-0 before:right-full before:flex before:w-5 before:items-center before:justify-center before:font-sans before:text-base before:leading-none before:tracking-normal before:text-edge before:content-['·']`;

interface SummaryProps {
    card: TripCard;
    timed: boolean;
    risk: Level | null;
    chance: number | null;
}

function Summary({ card, timed, risk, chance }: SummaryProps) {
    const now = useNow();
    const idle = leaveOf(card, now, timed).kind === 'none';
    const access = card.access ?? null;
    const fareLabel = card.fare ? fareText(card.fare.amount) : null;
    const fareTitle = card.fare ? `${card.fare.media} fare, one way` : undefined;

    return (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5 pt-0.75">
            <Risk risk={risk} />
            <Chance chance={chance} />
            <StepFree access={access} />
            <span className="flex-1" />
            <span className="flex min-h-6 flex-wrap items-center gap-x-5 gap-y-1 overflow-hidden">
                {idle && (
                    <span className={FACT}>
                        Next trip{' '}
                        <span className="text-meta-value text-cream">{fullClock(card.depart)}</span>
                    </span>
                )}
                <span className={FACT}>
                    Arrive{' '}
                    <span className="text-meta-value text-cream">{fullClock(card.arrive)}</span>
                </span>
                <span className={FACT}>
                    Transfers <span className="text-meta-value text-cream">{card.transfers}</span>
                </span>
                {fareLabel !== null && (
                    <span title={fareTitle} className={FACT}>
                        Fare <span className="text-meta-value text-cream">{fareLabel}</span>
                    </span>
                )}
            </span>
        </div>
    );
}

export default Summary;
