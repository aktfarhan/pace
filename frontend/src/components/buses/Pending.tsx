import Back from './Back';
import Failed from '@/components/layout/Failed';

// What Pending shows: what's being read, whether reading it failed, and its links
interface PendingProps {
    noun: string;
    isFailed: boolean;
    onBack: () => void;
    onRetry: () => void;
}

// A page still being read, or one that couldn't be, with the way back
function Pending({ noun, isFailed, onBack, onRetry }: PendingProps) {
    return (
        <div className="mx-auto flex w-full max-w-2xl flex-col gap-4">
            <Back onBack={onBack} />
            {isFailed ? (
                <Failed said={`Couldn't read this ${noun}`} retry={onRetry} />
            ) : (
                <p className="text-row text-faint">Reading the {noun}…</p>
            )}
        </div>
    );
}

export default Pending;
