import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Clock, MapPin } from 'lucide-react';
import { useEvents } from '../../hooks/useEvents';
import { useGuides } from '../../hooks/useGuides';
import type { Event } from '../../types/db';
import { eventDay, eventTime, isEventOver } from '../../utils/events';
import { SharedFrom } from '../community/SharedFrom';
import { Badge } from '../ui/badge';
import { Skeleton } from '../ui/skeleton';
import { BandTitle, FRAME } from './Band';

const HOME = { path: '/', name: 'Home' };
const BOX = 'rounded-2xl border border-border bg-card';

/** What is coming up, next to what is good to read before joining a trial. */
export function WhatIsOn() {
  return (
    <div className={`${FRAME} grid grid-cols-1 gap-x-12 gap-y-14 py-12 md:py-16 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]`}>
      <ComingEvents />
      <Guides />
    </div>
  );
}

function ComingEvents() {
  const { data = [], isLoading, error } = useEvents();
  // One whose registration has closed is still coming
  const events = data.filter(event => !isEventOver(event) && event.status !== 'cancelled')
    .sort((one, other) => one.event_date.localeCompare(other.event_date)).slice(0, 3);
  return (
    <section aria-labelledby="coming-events" className="space-y-6">
      <BandTitle id="coming-events" title="Coming events" text="Open to everyone. You need an account to register." />
      {isLoading ? <Skeleton className="h-32 rounded-2xl" />
        : error ? <p role="alert">The events could not be loaded. Please try again later.</p>
          : events.length === 0 ? <p className={`${BOX} p-6 text-muted-foreground`}>No event is planned right now.</p>
            : <ul className="space-y-3">{events.map(event => <li key={event.event_id}><EventRow event={event} /></li>)}</ul>}
      <More to="/events">See all events, and recordings of past ones</More>
    </section>
  );
}

/** An event with its day like a leaf of a calendar. */
function EventRow({ event }: { event: Event }) {
  const day = eventDay(event);
  return (
    <Link to={`/events/${event.event_id}`} state={{ back: HOME }} className={`${BOX} group flex items-center gap-4 p-4 transition-shadow hover:shadow-md sm:gap-6 sm:p-5`}>
      <span className="w-[4.5rem] shrink-0 self-start overflow-hidden rounded-xl border border-border text-center sm:w-20">
        <span className="block bg-brand-coral py-1 text-sm font-semibold text-brand-ink">{day.toLocaleDateString(undefined, { month: 'short' })}</span>
        <span className="block pt-1.5 text-3xl font-semibold leading-none">{day.getDate()}</span>
        <span className="block pb-1.5 pt-1 text-xs text-muted-foreground">{day.toLocaleDateString(undefined, { weekday: 'short' })}</span>
      </span>
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center gap-2"><Badge variant="secondary" className="capitalize">{event.type}</Badge><SharedFrom item={event} /></div>
        <h3 className="break-words text-lg font-semibold leading-snug group-hover:text-primary-color">{event.title}</h3>
        <p className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted-foreground">
          <span className="flex items-center gap-1.5"><Clock size={15} className="shrink-0" aria-hidden="true" />{eventTime(event)}</span>
          <span className="flex min-w-0 items-center gap-1.5"><MapPin size={15} className="shrink-0" aria-hidden="true" /><span className="min-w-0 break-words">{event.location || 'Online'}</span></span>
        </p>
      </div>
      <ArrowRight size={20} className="hidden shrink-0 text-primary-color transition-transform group-hover:translate-x-1 sm:block" aria-hidden="true" />
    </Link>
  );
}

/** Nothing at all while there is no guide. */
function Guides() {
  const { guides: { data = [] }, isLoading } = useGuides('', null);
  if (!isLoading && data.length === 0) return null;
  return (
    <section aria-labelledby="first-guides" className="space-y-6">
      <BandTitle id="first-guides" title="Good to know" text="Short guides about clinical trials, in plain words." />
      {isLoading ? <Skeleton className="h-56 rounded-2xl" /> : (
        <ul className={`${BOX} divide-y divide-border overflow-hidden`}>
          {data.slice(0, 4).map(guide => (
            <li key={guide.slug}>
              <Link to={`/guides/${guide.slug}`} className="group flex min-h-16 items-center justify-between gap-4 px-5 py-3.5 -outline-offset-4 hover:bg-muted/60">
                <span>
                  <span className="block font-semibold leading-snug group-hover:text-primary-color">{guide.title}</span>
                  {guide.reading_time_mins && <span className="text-sm text-muted-foreground">{guide.reading_time_mins} min to read</span>}
                </span>
                <ArrowRight size={18} className="shrink-0 text-primary-color transition-transform group-hover:translate-x-1" aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>
      )}
      <More to="/guides">See all guides</More>
    </section>
  );
}

const More = ({ to, children }: { to: string; children: ReactNode }) => (
  <Link to={to} className="group inline-flex min-h-11 items-center gap-2 font-medium text-primary-color hover:underline">
    {children}<ArrowRight size={18} className="transition-transform group-hover:translate-x-1" aria-hidden="true" />
  </Link>
);
