import { useId, useState } from 'react';

interface LongTextProps {
  text: string;
  /** What the button opens, such as "who can join": "Show all of who can join" for a screen reader */
  about: string;
  className?: string;
}

const LONG = 900; // characters: about ten lines on a computer

/** A text that can be very long: the first lines, and a button for the rest. */
export function LongText({ text, about, className = '' }: LongTextProps) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const style = `leading-relaxed whitespace-pre-line break-words ${className}`;
  if (text.length <= LONG) return <p className={style}>{text}</p>;
  return (
    <div className="space-y-2">
      <p id={id} className={`${style} ${open ? '' : 'line-clamp-10'}`}>{text}</p>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls={id}
        className="min-h-6 text-sm font-semibold text-primary-color underline-offset-4 hover:underline"
      >
        {open ? 'Show less' : 'Show all'}<span className="sr-only"> of {about}</span>
      </button>
    </div>
  );
}
