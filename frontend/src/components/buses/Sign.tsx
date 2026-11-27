import clsx from 'clsx';
import { SIGN } from './tints';

// What Sign shows: the route number, and whether it's drawn big
interface SignProps {
    isBig?: boolean;
    number: string;
}

// A route number on its square tag
function Sign({ isBig = false, number }: SignProps) {
    return (
        <span
            className={clsx(
                SIGN,
                isBig ? 'h-10 min-w-12 px-2 text-lg' : 'h-7 min-w-11 px-1.5 text-sm',
            )}
        >
            {number}
        </span>
    );
}

export default Sign;
