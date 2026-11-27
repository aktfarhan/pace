import clsx from 'clsx';
import { QUIET_BUTTON } from './tints';
import { ChevronLeft } from 'lucide-react';

// What Back does when tapped
interface BackProps {
    onBack: () => void;
}

// The link back to the Buses tab
function Back({ onBack }: BackProps) {
    return (
        <button type="button" onClick={onBack} className={clsx(QUIET_BUTTON, '-ml-1')}>
            <ChevronLeft size={16} strokeWidth={2} />
            Buses
        </button>
    );
}

export default Back;
