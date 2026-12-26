import { CalendarClock, CalendarX2, Flag, FolderKanban, HandCoins, ListChecks, Palmtree, Users, type LucideIcon } from 'lucide-react';
import type { CalendarEntry, CalendarKind, CalendarRepeats } from '../../services/staffService';

/** Days are text, as YYYY-MM-DD: they are the same everywhere, and they sort by themselves. */
const dayOf = (date: Date) => date.toLocaleDateString('en-CA');
const dateOf = (day: string) => new Date(`${day}T00:00`);

export function addDays(day: string, count: number): string {
  const [year, month, date] = day.split('-').map(Number);
  return dayOf(new Date(year, month - 1, date + count));
}
/** The first day of the month that many months later. */
export function addMonths(month: string, count: number): string {
  const [year, number] = month.split('-').map(Number);
  return dayOf(new Date(year, number - 1 + count, 1));
}

/** The weeks of a month, from Monday to Sunday. */
export function monthDays(month: string): string[] {
  const first = `${month.slice(0, 7)}-01`;
  const before = (dateOf(first).getDay() + 6) % 7;
  const length = dateOf(addDays(addMonths(first, 1), -1)).getDate();
  return Array.from({ length: Math.ceil((before + length) / 7) * 7 }, (_, i) => addDays(first, i - before));
}

export const monthName = (day: string) => dateOf(day).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
export const longDay = (day: string) => dateOf(day).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
export const shortDay = (day: string) => dateOf(day).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
export const clock = (moment: string) => new Date(moment).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
export const myTimeZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';

export const KINDS: Record<CalendarEntry['kind'], { label: string; many: string; icon: LucideIcon; tone: string }> = {
  meeting: { label: 'Meeting', many: 'Meetings', icon: Users, tone: 'trust-blue' },
  deadline: { label: 'Deadline', many: 'Deadlines', icon: CalendarClock, tone: 'trust-coral' },
  task: { label: 'Task', many: 'Tasks', icon: ListChecks, tone: 'trust-amber' },
  funding: { label: 'Fundraising deadline', many: 'Fundraising', icon: HandCoins, tone: 'trust-coral' },
  project: { label: 'Project deadline', many: 'Projects', icon: FolderKanban, tone: 'trust-coral' },
  event: { label: 'Event', many: 'Events', icon: Flag, tone: 'trust-purple' },
  day_off: { label: 'Day off', many: 'Days off', icon: CalendarX2, tone: 'trust-teal' },
  away: { label: "I'm away", many: 'Away', icon: Palmtree, tone: 'trust-grey' },
};
export const ALL_KINDS = Object.keys(KINDS) as CalendarEntry['kind'][];
/** Within a day: a day off, then the meetings by time, and who is away last. */
const placeOf = (e: CalendarEntry) => e.kind === 'day_off' ? -1 : ALL_KINDS.indexOf(e.kind);
export const inOneDay = (a: CalendarEntry, b: CalendarEntry) => placeOf(a) - placeOf(b) || (a.starts_at ?? '').localeCompare(b.starts_at ?? '');
export const LASTS: CalendarKind[] = ['event', 'day_off', 'away'];
export const REPEATS: CalendarKind[] = ['meeting', 'deadline'];

export function titleOf(e: CalendarEntry): string {
  if (e.kind === 'away') return e.is_mine ? 'You are away' : `${e.person_name} is away`;
  if (e.kind === 'task' && !e.is_mine) return `${e.title} (${e.person_name})`;
  return e.title ?? '';
}

/** From when to when it is for me. A meeting can be on another day here than where it was planned. */
export function onMyDays(e: CalendarEntry): { first: string; last: string } {
  const day = e.starts_at && dayOf(new Date(e.starts_at));
  return day ? { first: day, last: day } : { first: e.day, last: e.last_day };
}

/** How it repeats when it starts on this day: "Every month, on the second Tuesday". */
export function repeatText(repeats: CalendarRepeats, start: string): string {
  const weekday = dateOf(start).toLocaleDateString('en-GB', { weekday: 'long' });
  if (repeats === 'week') return `Every ${weekday}`;
  if (repeats === 'two_weeks') return `Every 2 weeks, on ${weekday}`;
  return `Every month, on the ${['first', 'second', 'third', 'fourth', 'last'][weekOf(start)]} ${weekday}`;
}
/** 0 to 4: the first to the fifth time this weekday is in the month. The fifth counts as the last. */
const weekOf = (day: string) => Math.floor((Number(day.slice(8)) - 1) / 7);

const plain = (day: string) => day.replaceAll('-', '');

/** Opens Google Calendar with it filled in, from this one on. It is a copy: what changes here later doesn't change there. */
export function googleLink(e: CalendarEntry): string {
  const at = (time?: string | null) => `${plain(e.day)}T${(time ?? '').slice(0, 5).replace(':', '')}00`;
  const values = new URLSearchParams({
    action: 'TEMPLATE', text: titleOf(e), details: [e.text, e.link].filter(Boolean).join('\n\n'),
    dates: e.start_time ? `${at(e.start_time)}/${at(e.end_time)}` : `${plain(e.day)}/${plain(addDays(e.last_day, 1))}`,
  });
  if (e.time_zone) values.set('ctz', e.time_zone);
  if (e.repeats) {
    const weekday = ['SU', 'MO', 'TU', 'WE', 'TH', 'FR', 'SA'][dateOf(e.starts_on).getDay()];
    const week = weekOf(e.starts_on);
    const rule = { week: 'FREQ=WEEKLY', two_weeks: 'FREQ=WEEKLY;INTERVAL=2', month: `FREQ=MONTHLY;BYDAY=${week === 4 ? -1 : week + 1}${weekday}` }[e.repeats];
    values.set('recur', `RRULE:${rule}${e.repeats_until ? `;UNTIL=${plain(e.repeats_until)}${e.start_time ? 'T235959Z' : ''}` : ''}`);
  }
  return `https://calendar.google.com/calendar/render?${values}`;
}
