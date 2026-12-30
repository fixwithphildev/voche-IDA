import type { Event } from '../../types/db';
import { longDay } from '../../utils/days';
import { languageName } from '../../utils/languages';

/** For those who approve an event: what else was filled in. */
export function EventExtras({ event }: { event: Event }) {
  const lines = [
    !!event.speakers?.length && `Speakers: ${event.speakers.map(({ name, about }) => (about ? `${name} (${about})` : name)).join(', ')}`,
    event.language && `Language: ${languageName(event.language)}`,
    event.max_participants && `Places: ${event.max_participants}`,
    event.last_day_to_register && `People can register until ${longDay(event.last_day_to_register)}`,
  ].filter(Boolean);
  if (lines.length === 0) return null;
  return <ul className="space-y-1 text-sm">{lines.map(line => <li key={String(line)} className="break-words">{line}</li>)}</ul>;
}
