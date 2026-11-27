// Two arcs, the live signal
function Live() {
    return (
        <svg
            width="11"
            height="11"
            viewBox="0 0 12 12"
            role="img"
            aria-label="Live"
            className="shrink-0 text-green"
        >
            <circle cx="2.5" cy="9.5" r="1.4" fill="currentColor" />
            <path
                d="M2 5.2a4.8 4.8 0 0 1 4.8 4.8"
                stroke="currentColor"
                strokeWidth="1.5"
                fill="none"
                strokeLinecap="round"
            />
            <path
                d="M2 1.6a8.4 8.4 0 0 1 8.4 8.4"
                stroke="currentColor"
                strokeWidth="1.5"
                fill="none"
                strokeLinecap="round"
                opacity="0.55"
            />
        </svg>
    );
}

export default Live;
