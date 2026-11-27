import { searchBuses } from '@/lib/pace';
import { useEffect, useState } from 'react';
import type { Found } from '@/types/bus';

// What a search found, and for which text
interface SearchResult {
    asked: string;
    found: Found | null;
    isFailed: boolean;
}

// What useFind is given: the text typed so far
interface UseFindParams {
    typed: string;
}

// Pause in typing before the search runs
const WAIT_MS = 150;

// The routes and stops the text typed so far could mean
export function useFind({ typed }: UseFindParams) {
    const [result, setResult] = useState<SearchResult>({
        asked: '',
        found: null,
        isFailed: false,
    });
    const asked = typed.trim();

    // Searches after a pause in typing, again whenever the trimmed text changes
    useEffect(() => {
        if (!asked) return;
        const control = new AbortController();

        // Waits for the pause, then asks
        const timer = setTimeout(async () => {
            try {
                const found = await searchBuses(asked, control.signal);
                setResult({ asked, found, isFailed: false });
            } catch (error) {
                if (control.signal.aborted) return;
                console.error(error);
                setResult({ asked, found: { buses: [], stops: [] }, isFailed: true });
            }
        }, WAIT_MS);

        return () => {
            clearTimeout(timer);
            control.abort();
        };
    }, [asked]);

    // Keeps the last matches up while the next search runs, and says whether they're for this text
    const isCurrent = asked !== '' && result.asked === asked;
    return {
        found: asked ? result.found : null,
        isFailed: isCurrent && result.isFailed,
        isCurrent,
    };
}
