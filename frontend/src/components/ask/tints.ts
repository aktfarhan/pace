// Rising into place
export const RISE =
    'transition-[opacity,translate,filter] duration-250 ease-out starting:translate-y-1.5 starting:opacity-0 starting:blur-xs motion-reduce:starting:translate-y-0 motion-reduce:starting:blur-none';

// The surface every answer sits on
export const SURFACE = 'rounded-card border border-edge bg-field px-5 text-cream sm:px-7';

// The shape every pill in a trip summary shares
export const PILL =
    'rounded-full border px-2.25 py-hair font-mono text-tag whitespace-nowrap uppercase';

// Each pill's colors, by how good the news is
export const TONES = {
    bad: 'border-red-fill/25 bg-red-fill/10 text-red',
    good: 'border-good/25 bg-good/10 text-good',
    warn: 'border-amber/25 bg-amber/10 text-amber',
} as const;
