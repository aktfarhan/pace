import clsx from 'clsx';
import type { ReactNode } from 'react';

// What MatchGroup shows: its heading, its rows, and whether a line sets it off from the group above
interface MatchGroupProps {
    label: string;
    children: ReactNode;
    hasDivider?: boolean;
}

// The heading over one kind of match
const HEADING = 'px-3.5 pt-2 pb-1 font-mono text-heading text-dim uppercase';

// One kind of match under its heading
function MatchGroup({ label, children, hasDivider = false }: MatchGroupProps) {
    return (
        <div className={clsx('flex flex-col', hasDivider && 'mt-1 border-t border-seam pt-1')}>
            <span className={clsx(HEADING, hasDivider && 'pt-2.5')}>{label}</span>
            {children}
        </div>
    );
}

export default MatchGroup;
