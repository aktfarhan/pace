import Plan from './Plan';
import Stamp from './Stamp';
import { placesOf } from '@/lib/trip';
import { Bookmark } from 'lucide-react';
import Spin from '@/components/layout/Spin';
import { SURFACE } from '@/components/ask/tints';
import { useEffect, useMemo, useState } from 'react';
import { isKept, readKept, saveTrip } from '@/lib/pace';
import { FAILED_MS, useMoment } from '@/hooks/useMoment';
import { BUBBLE, STAMP } from '@/components/layout/tints';
import type { Level, TripCard } from '@/types/answer';

interface TripPlanProps {
    card: TripCard;
    timed: boolean;
    risk: Level | null;
    chance: number | null;
    refresh: () => Promise<boolean>;
    refreshing: boolean;
}

function TripPlan({ card, timed, risk, chance, refresh, refreshing }: TripPlanProps) {
    const [saved, setSaved] = useState(() => isKept(card.origin, card.destination));
    const [failed, setFailed] = useMoment<'save' | 'refresh' | null>(null, FAILED_MS);

    // Every place the trip goes through, in order, again when the card changes
    const places = useMemo(() => placesOf(card), [card]);

    // Whether the trip stops on the way (saving keeps only its two ends), again when legs change
    const hasStops = useMemo(() => card.legs.some((leg) => leg.kind === 'stop'), [card.legs]);

    // Each place in order, joined by a quiet "to"
    const title = places.map((place, index) => (
        <span key={`${index}-${place}`}>
            {index > 0 && <span className="font-medium text-hush"> to </span>}
            {place}
        </span>
    ));

    // A trip saved on an earlier visit shows as saved
    useEffect(() => {
        let live = true;
        readKept().then(() => {
            if (live && isKept(card.origin, card.destination)) setSaved(true);
        });
        return () => {
            live = false;
        };
    }, [card.origin, card.destination]);

    const keep = async () => {
        if (saved) return;

        setSaved(true);
        setFailed(null);
        try {
            await saveTrip(card);
        } catch (error) {
            console.error(error);
            setSaved(false);
            setFailed('save');
        }
    };

    const tryAgain = async () => {
        setFailed(null);
        if (!(await refresh())) setFailed('refresh');
    };

    return (
        <div className={`${SURFACE} flex flex-col gap-3.5 pt-6.5 pb-5`}>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5">
                <div className="flex-auto text-title leading-tight text-bright">{title}</div>
                <div className="flex shrink-0 items-center gap-2">
                    {!hasStops && (
                        <button
                            type="button"
                            onClick={keep}
                            aria-disabled={saved}
                            title={saved ? 'Saved' : 'Save this trip'}
                            aria-label={saved ? 'Saved' : 'Save this trip'}
                            className={`${BUBBLE} self-stretch px-2.75 aria-disabled:pointer-events-none`}
                        >
                            <Bookmark
                                size={12}
                                strokeWidth={2.4}
                                fill={saved ? 'currentColor' : 'none'}
                                className={saved ? 'text-accent' : 'text-quiet'}
                            />
                        </button>
                    )}
                    <button
                        type="button"
                        onClick={tryAgain}
                        title="Refresh this plan"
                        aria-label="Refresh this plan"
                        className={STAMP}
                    >
                        <Stamp card={card} />
                        <Spin on={refreshing} />
                    </button>
                </div>
            </div>
            {failed !== null && (
                <span role="alert" className="-mt-1.5 text-row text-red">
                    {failed === 'save'
                        ? "Couldn't save this trip. Try again."
                        : "Couldn't refresh this plan. Showing the last one."}
                </span>
            )}
            <Plan card={card} timed={timed} risk={risk} chance={chance} />
        </div>
    );
}

export default TripPlan;
