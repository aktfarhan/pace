// A bus route
export interface Bus {
    name: string; // Its short name ("Harvard - Nubian")
    route: string; // Its id
    number: string; // The number on the bus
}

// A bus stop
export interface BusStop {
    code: string; // The number on its sign
    name: string; // Its name, as riders say it
    stop: string; // Its id
    town: string; // The town it's in
}

// What a search finds
export interface Found {
    buses: Bus[]; // Up to five routes
    stops: BusStop[]; // Up to five stops
}

// When the next buses come to one stop on one route
export interface Wait {
    last: string | null; // The clock time of the day's last bus, when the next one is it
    live: boolean; // Whether the next time is from the feed
    next: number | null; // Minutes to the next bus, or null when none are left today
    then: number | null; // Minutes to the one after
    first: string | null; // The clock time of tomorrow's first bus, when none are left
}

// Where one live bus sits along a line
export interface BusSpot {
    id: string; // The vehicle's id
    spot: number; // Its stop position, halves between stops
}

// One way a route runs
export interface Direction {
    toward: string; // Where it goes
    direction: number; // 0 or 1
}

// One stop on a route's line
export interface RouteStop {
    code: string; // The number on its sign
    name: string; // Its name, as riders say it
    stop: string; // Its id
}

// Everything the bus page shows
export interface RoutePage {
    name: string; // The route's short name ("Harvard - Nubian")
    wait: Wait | null; // The next buses at the rider's stop
    buses: BusSpot[] | null; // Each bus along the line, or null without the feed
    every: number | null; // Minutes between buses now
    route: string; // The route's id
    stops: RouteStop[]; // The main pattern's stops, in order
    number: string; // The number on the bus
    others: RouteStop[]; // Stops only the route's other patterns serve
    running: boolean; // Whether buses are out now
    direction: number; // The direction shown
    your_stop: RouteStop | null; // The rider's stop, when this direction serves it
    directions: Direction[]; // Every direction that runs today or tomorrow
    first_leaves: string | null; // When the next run starts, when none is out
}

// One route and direction leaving a stop
export interface Departure {
    wait: Wait; // The next buses
    route: string; // The route's id
    number: string; // The number on the bus
    toward: string; // Where it goes
    direction: number; // 0 or 1
}

// Everything the stop page shows
export interface StopBoard extends BusStop {
    rows: Departure[]; // One row per route and direction, soonest first
}

// One saved bus at its stop
export interface SavedBus {
    stop: string; // The stop's id
    wait: Wait; // The next buses there
    route: string; // The route's id
    number: string; // The number on the bus
    toward: string; // Where it goes
    direction: number; // 0 or 1
    stop_name: string; // The stop's name
}

// Every saved bus and stop, with their next times
export interface Board {
    buses: SavedBus[]; // One per saved bus that still runs
    stops: StopBoard[]; // One per saved stop that still exists
}

// A bus saved on this device: the route, which way, and the rider's stop
export interface KeptBus {
    stop: string;
    route: string;
    direction: number;
}

// What the Buses tab shows
export type View =
    | { kind: 'home' }
    | { kind: 'route'; stop?: string; route: string; direction?: number }
    | { kind: 'stop'; stop: string };
