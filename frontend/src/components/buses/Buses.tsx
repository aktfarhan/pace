import Home from './Home';
import BusPage from './BusPage';
import StopPage from './StopPage';
import { useCallback, useRef, useState } from 'react';
import type { View } from '@/types/bus';

// The Buses tab: home, a bus, or a stop
function Buses() {
    const topRef = useRef<HTMLDivElement>(null);
    const [view, setView] = useState<View>({ kind: 'home' });

    // Shows a page, starting at the top
    const handleNavigate = useCallback((next: View) => {
        setView(next);
        topRef.current?.closest('main')?.scrollTo({ top: 0 });
    }, []);

    return (
        <div ref={topRef}>
            {view.kind === 'home' && <Home onNavigate={handleNavigate} />}
            {view.kind === 'route' && (
                <BusPage
                    key={view.route}
                    stop={view.stop}
                    route={view.route}
                    direction={view.direction}
                    onNavigate={handleNavigate}
                />
            )}
            {view.kind === 'stop' && (
                <StopPage key={view.stop} stop={view.stop} onNavigate={handleNavigate} />
            )}
        </div>
    );
}

export default Buses;
