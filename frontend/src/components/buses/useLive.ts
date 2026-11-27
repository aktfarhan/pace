import { poll } from '@/lib/poll';
import { useEffect, useEffectEvent, useState } from 'react';

// What a read gave, and for which key
interface Reading<Data> {
    key: string;
    data: Data | null;
    isFailed: boolean;
}

// What useLive is given: the key that names what to read (null reads nothing), and the reader
interface UseLiveParams<Data> {
    key: string | null;
    read: (signal: AbortSignal) => Promise<Data>;
}

// Reads something now and every 30 seconds while the tab is visible
export function useLive<Data>({ key, read }: UseLiveParams<Data>) {
    const [reading, setReading] = useState<Reading<Data>>({
        key: '',
        data: null,
        isFailed: false,
    });
    const [tries, setTries] = useState(0);
    const latestRead = useEffectEvent(read);

    // Polls the reader, again whenever the key changes or a retry is asked for
    useEffect(() => {
        if (key === null) return;
        const control = new AbortController();

        // Reads once, keeping the last data for this key when a read fails
        const run = async () => {
            try {
                const data = await latestRead(control.signal);
                setReading({ key, data, isFailed: false });
            } catch (error) {
                if (control.signal.aborted) return;
                console.error(error);
                setReading((prev) => ({
                    key,
                    data: prev.key === key ? prev.data : null,
                    isFailed: true,
                }));
            }
        };

        const stop = poll(run);
        return () => {
            stop();
            control.abort();
        };
    }, [key, tries]);

    // A reading for another key doesn't count, but stays on hand while the new one loads
    const current = reading.key === key ? reading : { data: null, isFailed: false };
    return {
        data: current.data,
        last: reading.data,
        isFailed: current.isFailed,
        retry: () => setTries((prev) => prev + 1),
    };
}
