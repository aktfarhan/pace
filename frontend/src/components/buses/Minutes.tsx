// What Minutes shows, and how its number and unit look
interface MinutesProps {
    minutes: number;
    unitClass: string;
    numberClass: string;
}

// Minutes to a bus with "min" after it, or "Now"
function Minutes({ minutes, unitClass, numberClass }: MinutesProps) {
    const isNow = minutes === 0;

    return (
        <>
            <span className={numberClass}>{isNow ? 'Now' : minutes}</span>
            {!isNow && <span className={unitClass}>min</span>}
        </>
    );
}

export default Minutes;
