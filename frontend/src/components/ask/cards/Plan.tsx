import Leave from './Leave';
import LegBar from './LegBar';
import Summary from './Summary';
import Timeline from './Timeline';
import AccessNotes from './AccessNotes';
import type { Level, TripCard } from '@/types/answer';

interface PlanProps {
    card: TripCard;
    timed?: boolean;
    risk: Level | null;
    chance: number | null;
}

function Plan({ card, timed = false, risk, chance }: PlanProps) {
    const accessNotes = card.access?.notes ?? [];

    return (
        <>
            <div>
                <Leave card={card} timed={timed} />
                <div className="mt-3 flex flex-col gap-1.75">
                    <LegBar card={card} />
                    <Summary card={card} timed={timed} risk={risk} chance={chance} />
                    <AccessNotes notes={accessNotes} />
                </div>
            </div>
            <Timeline card={card} />
        </>
    );
}

export default Plan;
