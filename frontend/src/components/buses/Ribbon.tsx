import clsx from 'clsx';
import { PANEL } from './tints';
import { stopParts } from '@/lib/buses';
import { BusFront, ChevronLeft, ChevronRight } from 'lucide-react';
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { BusSpot, RouteStop } from '@/types/bus';

// What Ribbon draws: the line's ends, its buses and stops, your stop, and what picking a stop does
interface RibbonProps {
    from: string;
    buses: BusSpot[];
    stops: RouteStop[];
    toward: string;
    pickedIndex: number | null;
    onPick: (stop: RouteStop) => void;
}

// One stop's column, in pixels, and the line's side padding: the w-26 and px-3 classes below
const COLUMN_PX = 104;
const SIDE_PX = 12;

// How high the line runs, from the top of the list
const LINE_TOP_PX = 28;

// Where a stop's middle sits in its column, as a share of the column
const COLUMN_MIDDLE = 0.5;

// Share of the view an arrow slides
const SLIDE = 0.8;

// How near an end of the line, as a share of it, counts as there
const EDGE = 0.001;

// The arrows that slide the line
const ARROWS = [
    { way: -1, Icon: ChevronLeft, label: 'Earlier stops' },
    { way: 1, Icon: ChevronRight, label: 'Later stops' },
] as const;

// Every stop on one line you slide sideways, with the buses on it now
function Ribbon({ from, buses, stops, toward, pickedIndex, onPick }: RibbonProps) {
    const viewRef = useRef<HTMLDivElement>(null);
    const [seen, setSeen] = useState<[number, number]>([0, 1]);
    const isAtStart = seen[0] <= EDGE;
    const isAtEnd = seen[1] >= 1 - EDGE;

    // The line's stops as one string, so a refresh with the same stops keeps the view still
    const lineKey = useMemo(() => stops.map((stop) => stop.stop).join(','), [stops]);

    // Each stop's column: its labels, and how its dot and line halves look, again when the line changes
    const columns = useMemo(() => {
        const lastIndex = stops.length - 1;

        // Your stop's place, or past the end when none is picked, so nothing goes quiet
        const pickedAt = pickedIndex ?? Infinity;
        return stops.map((stop, index) => {
            const isEnd = index === 0 || index === lastIndex;
            const isHere = index === pickedIndex;
            const [cross, street] = stopParts(stop.name);
            const [, lastStreet] = index > 0 ? stopParts(stops[index - 1].name) : ['', ''];
            const endNote = index === 0 ? 'first stop' : 'last stop';
            const note = isEnd ? endNote : street;
            const isNewStreet = isEnd || street !== lastStreet;
            const noteLabel = isNewStreet ? note : '';
            const endLabel = index === 0 ? from : toward;
            return {
                key: `${stop.stop}:${index}`,
                stop,
                isEnd,
                isHere,
                label: isEnd ? endLabel : cross,
                caption: isHere ? 'Your stop' : noteLabel,
                hasLeft: index > 0,
                hasRight: index < lastIndex,
                isLeftQuiet: index > pickedAt,
                isRightQuiet: index >= pickedAt,
            };
        });
    }, [stops, pickedIndex, from, toward]);

    // Each bus on the line and on the bar under it, dimmed once it's past your stop
    const markers = useMemo(
        () =>
            buses.map((bus) => ({
                id: bus.id,
                left: SIDE_PX + (bus.spot + COLUMN_MIDDLE) * COLUMN_PX,
                share: `${((bus.spot + COLUMN_MIDDLE) / stops.length) * 100}%`,
                isGone: pickedIndex !== null && bus.spot > pickedIndex,
            })),
        [buses, stops.length, pickedIndex],
    );
    const pickedShare =
        pickedIndex !== null ? `${((pickedIndex + COLUMN_MIDDLE) / stops.length) * 100}%` : null;

    // Notes the part of the line in view, as shares of the whole
    const measureView = useCallback(() => {
        const box = viewRef.current;
        if (!box) return;
        const start = box.scrollLeft / box.scrollWidth;
        const end = (box.scrollLeft + box.clientWidth) / box.scrollWidth;
        setSeen([start, end]);
    }, []);

    // Centers your stop, when the line or your stop changes
    useLayoutEffect(() => {
        const box = viewRef.current;
        if (!box) return;
        const here = box.querySelector<HTMLElement>('[data-here]');
        const centered = here ? here.offsetLeft - box.clientWidth / 2 + here.offsetWidth / 2 : 0;
        box.scrollLeft = centered;
        measureView();
    }, [lineKey, pickedIndex, measureView]);

    // Measures again whenever the ribbon changes size, until it unmounts
    useEffect(() => {
        const box = viewRef.current;
        if (!box) return;
        const observer = new ResizeObserver(measureView);
        observer.observe(box);
        return () => observer.disconnect();
    }, [measureView]);

    // Slides the view most of its width either way
    const handleSlide = useCallback((way: number) => {
        const box = viewRef.current;
        if (!box) return;
        box.scrollBy({ left: way * box.clientWidth * SLIDE, behavior: 'smooth' });
    }, []);

    return (
        <div className="flex flex-col gap-2.5">
            <div className={clsx(PANEL, 'relative overflow-hidden')}>
                <div ref={viewRef} onScroll={measureView} className="overflow-x-auto">
                    <ol className="relative flex w-max px-3 pt-4 pb-4">
                        {columns.map((column) => (
                            <li
                                key={column.key}
                                data-here={column.isHere || undefined}
                                className="flex w-26 shrink-0"
                            >
                                <button
                                    type="button"
                                    onClick={() => onPick(column.stop)}
                                    aria-current={column.isHere || undefined}
                                    title={column.stop.name}
                                    className="group flex w-full cursor-pointer flex-col items-center gap-2.5 rounded-row pb-1 outline-none focus-visible:bg-white/5"
                                >
                                    <span className="relative flex h-6 w-full items-center justify-center">
                                        {column.hasLeft && (
                                            <span
                                                className={clsx(
                                                    'absolute top-1/2 left-0 h-0.5 w-1/2 -translate-y-1/2',
                                                    column.isLeftQuiet
                                                        ? 'bg-bus-fill/12'
                                                        : 'bg-bus-fill/30',
                                                )}
                                            />
                                        )}
                                        {column.hasRight && (
                                            <span
                                                className={clsx(
                                                    'absolute top-1/2 right-0 h-0.5 w-1/2 -translate-y-1/2',
                                                    column.isRightQuiet
                                                        ? 'bg-bus-fill/12'
                                                        : 'bg-bus-fill/30',
                                                )}
                                            />
                                        )}
                                        <span
                                            className={clsx(
                                                'relative z-10 rounded-full bg-rail transition duration-150 ease-out',
                                                column.isHere
                                                    ? 'size-4 stop-here border-bright'
                                                    : column.isEnd
                                                      ? 'size-3 stop-end border-bus-fill group-hover:scale-125'
                                                      : 'size-2.5 border-2 border-bus-fill/70 group-hover:scale-130 group-hover:border-bus-fill',
                                            )}
                                        />
                                    </span>
                                    <span className="flex flex-col items-center gap-0.5 px-1.5 text-center">
                                        <span
                                            className={clsx(
                                                'text-cross transition-colors ease-out',
                                                column.isHere
                                                    ? 'font-strong text-bright'
                                                    : column.isEnd
                                                      ? 'text-bright'
                                                      : 'text-soft group-hover:text-cream',
                                            )}
                                        >
                                            {column.label}
                                        </span>
                                        {column.caption && (
                                            <span
                                                className={clsx(
                                                    'text-street',
                                                    column.isHere ? 'text-bus' : 'text-faint',
                                                )}
                                            >
                                                {column.caption}
                                            </span>
                                        )}
                                    </span>
                                </button>
                            </li>
                        ))}
                        {markers.map((marker) => (
                            <span
                                key={marker.id}
                                aria-hidden="true"
                                style={{ left: marker.left, top: LINE_TOP_PX }}
                                className={clsx(
                                    'pointer-events-none absolute z-20 grid size-6 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border border-bus-fill/40 bg-bus-chip text-bus',
                                    marker.isGone && 'opacity-40',
                                )}
                            >
                                <BusFront size={12} strokeWidth={2.2} />
                            </span>
                        ))}
                    </ol>
                </div>
                <span className="pointer-events-none absolute inset-y-0 left-0 w-8 bg-linear-to-r from-rail to-transparent" />
                <span className="pointer-events-none absolute inset-y-0 right-0 w-8 bg-linear-to-l from-rail to-transparent" />
            </div>

            <div className="flex items-center gap-3 px-1">
                <span className="relative h-1.5 flex-1 rounded-full bg-white/6">
                    <span
                        style={{
                            left: `${seen[0] * 100}%`,
                            width: `${(seen[1] - seen[0]) * 100}%`,
                        }}
                        className="absolute inset-y-0 rounded-full bg-white/14"
                    />
                    {markers.map((marker) => (
                        <span
                            key={marker.id}
                            style={{ left: marker.share }}
                            className={clsx(
                                'absolute top-1/2 size-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-bus',
                                marker.isGone && 'opacity-40',
                            )}
                        />
                    ))}
                    {pickedShare !== null && (
                        <span
                            style={{ left: pickedShare }}
                            className="absolute top-1/2 h-3 w-0.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-bright"
                        />
                    )}
                </span>
                <span className="hidden shrink-0 items-center gap-1.5 sm:flex">
                    {ARROWS.map(({ way, Icon, label }) => (
                        <button
                            type="button"
                            key={way}
                            disabled={way < 0 ? isAtStart : isAtEnd}
                            onClick={() => handleSlide(way)}
                            aria-label={label}
                            className="grid size-8 cursor-pointer place-items-center rounded-full border border-edge bg-bubble text-soft transition ease-out hover:border-ghost hover:text-cream active:scale-94 disabled:cursor-default disabled:opacity-40 disabled:hover:border-edge disabled:hover:text-soft"
                        >
                            <Icon size={15} strokeWidth={2.2} />
                        </button>
                    ))}
                </span>
            </div>
        </div>
    );
}

export default Ribbon;
