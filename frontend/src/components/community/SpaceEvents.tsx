import { Calendar, CheckCircle2, Clock, MapPin, Plus } from 'lucide-react';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { CardLink } from '../ui/CardLink';
import { Skeleton } from '../ui/skeleton';
import { SuggestEventModal } from '../events/SuggestEventModal';
import { WatchRecording } from '../events/WatchRecording';
import { useSpaceEvents } from '../../hooks/useCommunityItems';
import { useMyEventIds } from '../../hooks/useEvents';
import type { Space } from '../../services/communitySpaceService';
import type { Event } from '../../types/db';
import { eventDay, eventTime, isEventOver, isFull } from '../../utils/events';
import { MyWaitingItems } from './MyWaitingItems';
import { SharedFrom } from './SharedFrom';

/** The events of one community. Registering, changing and the link to join are on the event's own page. */
export function SpaceEvents({ space }: { space: Space }) {
  const { data: events = [], isLoading, error } = useSpaceEvents(space.community_id);
  const mine = useMyEventIds();
  const coming = events.filter(event => !isEventOver(event));
  const past = events.filter(event => isEventOver(event) && event.status !== 'cancelled').reverse(); // the newest first

  return (
    <div className="space-y-6">
      {space.can_write && (
        <div className="flex justify-end">
          <SuggestEventModal space={space}>
            <Button className="cursor-pointer gap-2"><Plus size={18} />{space.can_moderate ? 'Add an event' : 'Suggest an event'}</Button>
          </SuggestEventModal>
        </div>
      )}
      <MyWaitingItems space={space} kind="event" />
      {isLoading ? <Skeleton className="h-40 w-full rounded-xl" /> : error ? (
        <Card role="alert" className="p-10 text-center text-muted-foreground">The events could not be loaded. Please try again later.</Card>
      ) : (
        <>
          <section className="space-y-3">
            <h2 className="text-lg font-semibold">Coming up</h2>
            {coming.length === 0 ? (
              <Card className="space-y-2 border-dashed p-10 text-center shadow-none">
                <Calendar size={40} className="mx-auto text-muted-foreground opacity-40" aria-hidden="true" />
                <p className="text-sm text-muted-foreground">No events are planned here yet.</p>
              </Card>
            ) : <ul className="space-y-3">{coming.map(event => <EventRow key={event.event_id} event={event} space={space} registered={mine.has(event.event_id)} />)}</ul>}
          </section>
          {past.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-lg font-semibold">Past events</h2>
              <ul className="space-y-3">{past.map(event => <EventRow key={event.event_id} event={event} space={space} />)}</ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}

function EventRow({ event, space, registered = false }: { event: Event; space: Space; registered?: boolean }) {
  const day = eventDay(event);
  return (
    <li>
      <Card className="flex flex-col gap-4 p-4 shadow-sm sm:flex-row sm:items-center">
        <div className="flex shrink-0 items-baseline justify-center gap-1.5 rounded-lg bg-muted/40 px-4 py-2 sm:w-20 sm:flex-col sm:items-center sm:gap-0 sm:py-3">
          <span className="text-xl font-semibold">{day.getDate()}</span>
          <span className="text-sm text-muted-foreground">{day.toLocaleDateString(undefined, { month: 'short' })} {day.getFullYear()}</span>
        </div>
        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="outline" className="font-normal capitalize text-muted-foreground">{event.type}</Badge>
            {event.status === 'cancelled' && <Badge variant="destructive">Cancelled</Badge>}
            {registered && event.status !== 'cancelled' && <Badge variant="secondary" className="gap-1"><CheckCircle2 size={12} aria-hidden="true" />You are registered</Badge>}
            {isFull(event) && !registered && !isEventOver(event) && event.status !== 'cancelled' && <Badge variant="secondary">Full</Badge>}
            <SharedFrom item={event} here={space.slug} />
          </div>
          <h3 className="break-words font-semibold"><CardLink to={`/events/${event.event_id}`} back={{ path: `/community/${space.slug}?tab=events`, name: space.name }}>{event.title}</CardLink></h3>
          <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
            <span className="flex items-center gap-1.5"><Clock size={14} className="shrink-0" aria-hidden="true" />{eventTime(event)}</span>
            <span className="flex min-w-0 items-center gap-1.5"><MapPin size={14} className="shrink-0" aria-hidden="true" /><span className="break-words">{event.location || 'Online'}</span></span>
          </p>
        </div>
        {event.recording_link && <WatchRecording link={event.recording_link} size="sm" className="gap-2" />}
      </Card>
    </li>
  );
}
