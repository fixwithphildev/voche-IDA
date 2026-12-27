import type { Event } from '../types/db';

/** YYYY-MM-DD where the visitor is. */
export function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/** Nobody can register any more: the deadline has passed, or the event has started. */
export const isEventPassed = (event: Event) => {
  if (event.registration_deadline) {
    if (new Date(event.registration_deadline) < new Date()) {
      return true;
    }
  }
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

/** It has taken place. An event whose registration has closed can still be upcoming. */
export const isEventOver = (event: Event) => event.status === 'completed' || event.event_date < today();

/** The server only allows a recording from the day of the event on. */
export const canHaveRecording = (event: Event) => event.status !== 'cancelled' && event.event_date <= today();

/** "youtube.com": people see where a link goes before they click it. */
export function siteName(link: string): string {
  try {
    return new URL(link).hostname.replace(/^www\./, '');
  } catch {
    return 'another website';
  }
}

/** What is wrong with the link to a recording, or null. The server checks the same. */
export function recordingLinkError(link: string): string | null {
  const message = 'Paste the full link. It must start with https://';
  if (/\s/.test(link)) return message;
  try {
    const url = new URL(link);
    return url.protocol === 'https:' && url.hostname.includes('.') && !url.username ? null : message;
  } catch {
    return message;
  }
}
