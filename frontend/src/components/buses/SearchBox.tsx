import clsx from 'clsx';
import { useCallback } from 'react';
import { Search, X } from 'lucide-react';
import { FIELD, FIELD_TEXT } from './tints';
import type { ChangeEvent, KeyboardEvent } from 'react';

// What SearchBox shows, and what typing and Enter do
interface SearchBoxProps {
    typed: string;
    onType: (text: string) => void;
    onPickFirst: () => void;
}

// The search box, with a clear button once something is typed
function SearchBox({ typed, onType, onPickFirst }: SearchBoxProps) {
    // Passes each change of the text up
    const handleChange = useCallback(
        (event: ChangeEvent<HTMLInputElement>) => onType(event.target.value),
        [onType],
    );

    // Escape clears the box, Enter opens the best match
    const handleKeyDown = useCallback(
        (event: KeyboardEvent<HTMLInputElement>) => {
            if (event.key === 'Escape') onType('');
            if (event.key === 'Enter') onPickFirst();
        },
        [onType, onPickFirst],
    );

    // Empties the box
    const handleClear = useCallback(() => onType(''), [onType]);

    return (
        <div className={FIELD}>
            <Search size={16} strokeWidth={2} className="shrink-0 text-faint" />
            <span className="relative flex min-w-0 flex-1">
                <input
                    value={typed}
                    onChange={handleChange}
                    onKeyDown={handleKeyDown}
                    aria-label="Bus number or stop"
                    autoComplete="off"
                    enterKeyHint="search"
                    className={FIELD_TEXT}
                />
                {!typed && (
                    <span
                        aria-hidden="true"
                        className={clsx(
                            FIELD_TEXT,
                            'pointer-events-none absolute inset-0 truncate text-quiet',
                        )}
                    >
                        <span className="sm:hidden">Bus number or stop</span>
                        <span className="hidden sm:inline">
                            Bus number, stop name, or the number on a stop&apos;s sign
                        </span>
                    </span>
                )}
            </span>
            {typed && (
                <button
                    type="button"
                    onClick={handleClear}
                    aria-label="Clear"
                    className="grid size-7.5 shrink-0 cursor-pointer place-items-center rounded-place text-ghost transition-colors ease-out hover:text-soft"
                >
                    <X size={15} strokeWidth={2.2} />
                </button>
            )}
        </div>
    );
}

export default SearchBox;
