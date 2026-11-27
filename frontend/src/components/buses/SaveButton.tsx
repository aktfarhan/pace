import clsx from 'clsx';
import { Bookmark, BookmarkCheck } from 'lucide-react';

// What SaveButton shows: whether the list is full, whether this is saved, and what tapping does
interface SaveButtonProps {
    isFull: boolean;
    isSaved: boolean;
    onToggle: () => void;
}

// Saves or forgets what the page shows, and says when the saved list has no room
function SaveButton({ isFull, isSaved, onToggle }: SaveButtonProps) {
    const isBlocked = isFull && !isSaved;
    const label = isSaved ? 'Saved' : isBlocked ? 'List full' : 'Save';

    return (
        <button
            type="button"
            disabled={isBlocked}
            onClick={onToggle}
            aria-pressed={isSaved}
            className={clsx(
                'flex shrink-0 cursor-pointer items-center gap-1.75 rounded-full border px-3.25 py-1.75 text-row whitespace-nowrap transition ease-out active:scale-96 disabled:cursor-default disabled:opacity-40',
                isSaved
                    ? 'border-accent/25 bg-picked text-accent hover:border-accent/40'
                    : 'border-edge bg-bubble text-soft hover:border-ghost hover:text-cream disabled:hover:border-edge disabled:hover:text-soft',
            )}
        >
            {isSaved ? (
                <BookmarkCheck size={14} strokeWidth={2} />
            ) : (
                <Bookmark size={14} strokeWidth={2} />
            )}
            {label}
        </button>
    );
}

export default SaveButton;
