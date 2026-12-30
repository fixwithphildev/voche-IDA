import type { Event } from '../types/db';
import { dayOf, today } from './days';

/** Nobody can register any more: the deadline has passed, or the event has started. */
export const isEventPassed = (event: Event) => {
  if (event.registration_deadline) {
    if (new Date(event.registration_deadline) < new Date()) {
      return true;
    }
  }
  if (event.starts_at) return new Date(event.starts_at) < new Date();
  if (event.event_date) {
    const eventDateTime = new Date(`${event.event_date}T${event.event_time || '23:59:59'}`);
    if (!isNaN(eventDateTime.getTime())) {
      return eventDateTime < new Date();
    }
    const startOfToday = new Date();
    startOfToday.setHours(0, 0, 0, 0);
    const evDate = new Date(event.event_date);
    return evDate < startOfToday;
  }
  return false;
};

/** Who runs an event: the VOCHE Team, and in a community also its moderators. */
export const whoRunsIt = (event: Event) => (event.community_slug ? 'the moderators and the VOCHE Team' : 'the VOCHE Team');

/** All places are taken. */
export const isFull = (event: Event) => !!event.max_participants && event.participants >= event.max_participants;

/** "12 registered", or "12 of 30 registered". */
export const howManyRegistered = (event: Event) =>
  `${event.participants} ${event.max_participants ? `of ${event.max_participants} ` : ''}registered`;

const HOUR = 60 * 60_000;

/** It has taken place: its day has passed where the visitor is, and it is not still going on around midnight.
 *  An event whose registration has closed can still be upcoming. */
export function isEventOver(event: Event): boolean {
  if (event.status === 'completed') return true;
  if (!event.starts_at) return event.event_date < today();
  const start = new Date(event.starts_at);
  return dayOf(start) < today() && Date.now() > start.getTime() + 3 * HOUR;
}

/** Its day on the calendar of the organiser. A date alone would count as midnight in London: a day too early in America. */
export const eventDay = (event: Event) => new Date(`${event.event_date}T00:00`);

/** Its day on the calendar of the visitor, which can be the day before or after. YYYY-MM-DD */
export const dayForMe = (event: Pick<Event, 'starts_at' | 'event_date'>) => event.starts_at ? dayOf(new Date(event.starts_at)) : event.event_date;

const CLOCK: Intl.DateTimeFormatOptions = { hour: 'numeric', minute: '2-digit' };

/** "4:00 PM UTC" or "4:00 PM Lagos time": the clock of the organiser. */
export function eventTime(event: Pick<Event, 'event_date' | 'event_time' | 'timezone'>): string {
  const zone = event.timezone ?? '';
  const place = zone.includes('/') ? `${zone.split('/').pop()!.replace(/_/g, ' ')} time` : zone;
  return `${new Date(`${event.event_date}T${event.event_time}`).toLocaleTimeString(undefined, CLOCK)} ${place}`.trim();
}

/** "3:00 PM" on the clock of the visitor, or on that of the organiser when its time zone is unknown. */
export const timeHere = (event: Pick<Event, 'starts_at' | 'event_date' | 'event_time' | 'timezone'>) =>
  event.starts_at ? new Date(event.starts_at).toLocaleTimeString(undefined, CLOCK) : eventTime(event);

/** The same moment on the clock of the visitor, with the day when that is another one. Null when both clocks agree. */
export function timeForMe(event: Event): string | null {
  if (!event.starts_at) return null;
  const start = new Date(event.starts_at);
  if (start.getTime() === new Date(`${event.event_date}T${event.event_time}`).getTime()) return null;
  return dayOf(start) === event.event_date ? start.toLocaleTimeString(undefined, CLOCK) : startForMe(event.starts_at);
}

/** The server only allows a recording or slides from the day of the event on. */
export const canHaveMaterials = (event: Event) => event.status !== 'cancelled' && event.event_date <= today();

/** Someone can still plan to go: it is published, not cancelled and not over. */
export const canBePlanned = (event: Event) =>
  !isEventOver(event) && event.status !== 'cancelled' && (event.approval_status ?? 'approved') === 'approved';

/** "Tuesday, December 29, 3:00 PM", on the clock of the visitor. */
export const startForMe = (startsAt: string) => new Date(startsAt).toLocaleString(undefined, {
  weekday: 'long', month: 'long', day: 'numeric', ...CLOCK,
});

// Nobody is asked when an event ends. The calendar file uses the same length (event_calendar_service.py).
const LENGTH = HOUR;

/** Opens Google Calendar with the event filled in. */
export function googleCalendarLink(event: Event, startsAt: string): string {
  const moment = (time: number) => new Date(time).toISOString().replace(/[-:]|\.\d+/g, '');
  const start = new Date(startsAt).getTime();
  const about = event.description.length > 800 ? `${event.description.slice(0, 800)}...` : event.description; // a link can't be very long
  return `https://calendar.google.com/calendar/render?${new URLSearchParams({
    action: 'TEMPLATE',
    text: event.title,
    dates: `${moment(start)}/${moment(start + LENGTH)}`,
    details: `${about}\n\n${window.location.origin}/events/${event.event_id}`,
    location: event.location ?? '',
  })}`;
}

/** "youtube.com": people see where a link goes before they click it. */
export function siteName(link: string): string {
  try {
    return new URL(link).hostname.replace(/^www\./, '');
  } catch {
    return 'another website';
  }
}

/** What is wrong with the link to a recording or slides, or null. The server checks the same. */
export function fullLinkError(link: string): string | null {
  const message = 'Paste the full link. It must start with https://';
  if (/\s/.test(link)) return message;
  try {
    const url = new URL(link);
    return url.protocol === 'https:' && url.hostname.includes('.') && !url.username ? null : message;
  } catch {
    return message;
  }
}
