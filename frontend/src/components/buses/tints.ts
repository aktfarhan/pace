// A calm card, the same surface as the search box
export const PANEL = 'rounded-tile border border-seam bg-rail';

// A route number's square tag, as RL and OL are drawn
export const SIGN =
    'inline-grid shrink-0 place-items-center rounded-chip border border-bus-fill/28 bg-bus-fill/12 font-mono font-semibold text-bus tabular-nums';

// A tappable card lifts a little under the pointer
export const TAPPABLE =
    'cursor-pointer text-left transition ease-out hover:border-edge active:scale-99';

// The back link and other quiet text buttons
export const QUIET_BUTTON =
    'flex w-fit cursor-pointer items-center gap-1 text-row text-hush transition-colors ease-out hover:text-cream';

// A search field, the same shape as the question box
export const FIELD =
    'flex items-center gap-2.5 rounded-tile border border-line bg-panel py-0.5 pr-1.5 pl-4 transition-colors ease-out focus-within:border-accent/30 hover:not-focus-within:border-edge contrast-more:focus-within:border-accent';

// The text inside a search field
export const FIELD_TEXT =
    'min-w-0 flex-1 bg-transparent py-2.25 text-sm/6 text-cream outline-none pointer-coarse:text-base/6.5';
