// One route leaving one stop in one direction
export interface Departure {
    route_id: string;
    short_name: string;
    label: string;
    route_type: number;
    station: string;
    destination: string;
    times: string[];
    live: boolean;
}

// What is leaving a stop, soonest first
export interface DeparturesCard {
    kind: 'departures';
    departures: Departure[];
    retrieved_at: string;
}

// One direction's first or last departure
export interface EdgeDirection {
    destination: string;
    time: string;
}

// The first or last departures at a stop, one per direction
export interface EdgeCard {
    kind: 'edge';
    edge: string;
    route_id: string;
    label: string;
    station: string;
    day: string;
    directions: EdgeDirection[];
    retrieved_at: string;
}

// One walk, or a transfer inside a station
export interface WalkLeg {
    kind: 'walk';
    destination: string;
    transfer: boolean;
    depart: string;
    arrive: string;
}

// One ride from boarding to alighting
export interface RideLeg {
    kind: 'ride';
    route_id: string;
    label: string;
    destination: string;
    depart: string;
    arrive: string;
}

// A stop on the way, where one part of a trip ends and the next begins
export interface StopLeg {
    kind: 'stop'; // Always "stop"
    at: [number, number]; // Where the stop is, [lat, lon]
    arrive: string; // When the rider gets there, ISO
    depart: string; // When the next part leaves, ISO
    destination: string; // The stop's name
}

// A long wait between legs
export interface Wait {
    kind: 'wait';
    station: string;
    depart: string;
    arrive: string;
}

// One row of a trip's timeline: a leg, a stop, or a long wait
export type TimelineRow = WalkLeg | RideLeg | StopLeg | Wait;

// What a trip costs one way, as one fare medium pays it
export interface Fare {
    media: string; // The fare medium ("CharlieCard")
    amount: number; // Dollars
}

// Whether a trip works without stairs, and what may get in the way
export interface Access {
    notes: string[]; // Stations and transfers that aren't step-free, then outage headlines
    step_free: boolean | null; // Whether every stop and transfer is step-free, null when unknown
}

// One planned trip
export interface TripCard {
    kind: 'trip';
    origin: string;
    destination: string;
    origin_at: [number, number];
    destination_at: [number, number];
    depart: string;
    arrive: string;
    transfers: number;
    live: boolean;
    service_date: string;
    deadline: string | null;
    legs: (WalkLeg | RideLeg | StopLeg)[];
    fare?: Fare | null;
    access?: Access | null;
    retrieved_at: string;
}

// One trip end already found
export interface Spot {
    label: string;
    lat: number;
    lon: number;
}

// A trip to plan with no question to read
export interface Picked {
    query: string;
    origin: string | Spot;
    destination: string | Spot;
    day: string | null;
    deadline: string | null;
    leave_at: string | null;
    stops?: (string | Spot)[];
}

// One place offered when a trip's end wasn't clear
export interface Choice {
    label: string;
    question: string;
    pick: Picked;
}

// Places to pick from when a trip's end wasn't found or was unclear
export interface ChoicesCard {
    kind: 'choices';
    choices: Choice[];
}

// The structure an answer draws
export type Card = DeparturesCard | EdgeCard | TripCard | ChoicesCard;

// How risky a trip is
export type Level = 'low' | 'mid' | 'high';

// What /v1/ask returns
export interface Answer {
    answer: string;
    intent: Intent;
    sources: string[];
    risk: Level | null;
    chance: number | null;
    should_refuse: boolean;
    refuse_reason: string | null;
    card: Card | null;
    again?: Picked | null;
}

// The domain of the query
export type Intent = 'route' | 'alert' | 'schedule' | 'info' | 'off-topic';

// A stage the pipeline reports
export type Stage = 'classify' | 'retrieve' | 'plan' | 'alerts' | 'departures' | 'generate';
