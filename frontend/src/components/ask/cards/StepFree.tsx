import clsx from 'clsx';
import { PILL, TONES } from '../tints';
import { accessPill } from '@/lib/trip';
import { Accessibility } from 'lucide-react';
import type { Access } from '@/types/answer';

// What StepFree shows: the trip's access, when known
interface StepFreeProps {
    access: Access | null;
}

// Whether the trip works without stairs, as a pill beside the risk
function StepFree({ access }: StepFreeProps) {
    const pill = accessPill(access);
    if (pill === null) return null;

    return (
        <span
            className={clsx(
                PILL,
                'inline-flex items-center gap-1.5',
                pill.isWarning ? TONES.warn : TONES.good,
            )}
        >
            <Accessibility size={11} strokeWidth={2.2} aria-hidden="true" />
            {pill.label}
        </span>
    );
}

export default StepFree;
