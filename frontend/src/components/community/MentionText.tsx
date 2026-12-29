import { Fragment } from 'react';

/** What someone wrote, with the names of the people they mention standing out. */
export function MentionText({ text, names }: { text: string; names?: string[] }) {
  if (!names?.length) return <>{text}</>;
  const escaped = [...new Set(names)].sort((one, other) => other.length - one.length).map(name => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  // With the brackets, split() also returns the mentions: they are at the odd places
  const parts = text.split(new RegExp(`(@(?:${escaped.join('|')})(?![\\p{L}\\p{N}_]))`, 'u'));
  return <>{parts.map((part, i) => (i % 2 ? <strong key={i} className="rounded bg-muted px-1 font-semibold text-foreground">{part}</strong> : <Fragment key={i}>{part}</Fragment>))}</>;
}
