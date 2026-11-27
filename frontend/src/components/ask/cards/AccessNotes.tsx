import { TriangleAlert } from 'lucide-react';

// What AccessNotes lists: stations and transfers that aren't step-free, then outages on the way
interface AccessNotesProps {
    notes: string[];
}

// The reasons a trip may need stairs, one per line
function AccessNotes({ notes }: AccessNotesProps) {
    if (notes.length === 0) return null;

    return (
        <ul className="flex flex-col gap-1">
            {notes.map((note) => (
                <li key={note} className="flex items-start gap-1.5 text-row text-amber">
                    <TriangleAlert
                        size={13}
                        strokeWidth={2}
                        aria-hidden="true"
                        className="mt-0.5 shrink-0"
                    />
                    <span>{note}</span>
                </li>
            ))}
        </ul>
    );
}

export default AccessNotes;
