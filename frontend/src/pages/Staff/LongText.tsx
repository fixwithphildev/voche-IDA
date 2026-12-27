import { useState } from 'react';
import { ExternalLink } from 'lucide-react';

const isLong = (text: string) => text.length > 600 || text.split('\n').length > 10;

/** A text that someone wrote, cut when it is long until they ask for all of it. */
export default function LongText({ text }: { text: string }) {
  const [whole, setWhole] = useState(!isLong(text));
  return (
    <>
      <p className={`break-words whitespace-pre-line ${whole ? '' : 'line-clamp-6'}`}>{text}</p>
      {isLong(text) && (
        <button type="button" onClick={() => setWhole(!whole)} aria-expanded={whole} className="block text-sm font-medium text-primary hover:underline cursor-pointer min-h-11 md:min-h-0">
          {whole ? 'Show less' : 'Read all of it'}
        </button>
      )}
    </>
  );
}

/** Where it goes, without https:// */
export function OutsideLink({ link }: { link: string }) {
  return (
    <a href={link} target="_blank" rel="noopener noreferrer" className="text-sm text-primary hover:underline flex w-fit items-center gap-1.5 break-all">
      <ExternalLink size={14} className="shrink-0" aria-hidden /> {link.replace(/^https?:\/\/(www\.)?/i, '').replace(/\/$/, '')}
    </a>
  );
}
