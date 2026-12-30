import { useState, type FormEvent, type ReactNode } from 'react';
import { Loader2 } from 'lucide-react';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '../ui/dialog';
import { EventFields, eventReady, eventToSend, myTimezone, type EventForm } from './EventFields';
import { useChangeEvent } from '../../hooks/useEvents';
import { addDays, daysBetween, today } from '../../utils/days';
import { isEventOver } from '../../utils/events';
import type { Event } from '../../types/db';

const isOnline = (event: Event) => !!event.virtual_link || !event.location || /^(online|virtual)$/i.test(event.location);

const toForm = (event: Event): EventForm => ({
  title: event.title,
  type: event.type,
  organizer: event.organizer,
  date: event.event_date,
  time: event.event_time.slice(0, 5),
  timezone: event.timezone,
  format: isOnline(event) ? 'online' : 'in_person',
  link: event.virtual_link ?? '',
  location: isOnline(event) && /^(online|virtual)$/i.test(event.location ?? '') ? '' : event.location ?? '',
  description: event.description,
  speakers: (event.speakers ?? []).map(({ name, about }) => ({ name, about: about ?? '' })),
  language: event.language ?? '',
  places: event.max_participants ? String(event.max_participants) : '',
  lastDay: event.last_day_to_register ?? '',
});

/** What people who want to come have to know. The server decides who is told (event_change_service.py). */
const NEWS: (keyof EventForm)[] = ['date', 'time', 'timezone', 'format', 'link', 'location'];

/** For those who run the event: correct it. */
export function ChangeEventModal({ event, children }: { event: Event; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(() => toForm(event));
  const save = useChangeEvent(event.event_id);
  const before = toForm(event);
  const over = isEventOver(event);
  const differs = (field: keyof EventForm) => JSON.stringify(form[field]) !== JSON.stringify(before[field]);
  const changed = (Object.keys(form) as (keyof EventForm)[]).some(differs);
  const ready = changed && eventReady(form, over) && !save.isPending;

  /** The last day to register moves along with the event, until someone chooses another one. */
  const lastDayFor = (date: string) => date ? addDays(before.lastDay, daysBetween(before.date, date)) : before.lastDay;
  const handleChange = (next: EventForm) => {
    const moves = next.date !== form.date && before.lastDay && form.lastDay === lastDayFor(form.date);
    setForm(moves ? { ...next, lastDay: lastDayFor(next.date) } : next);
  };

  const handleOpen = (next: boolean) => {
    if (save.isPending) return;
    if (next) setForm(before);
    setOpen(next);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!ready) return;
    const sent = eventToSend(form, over);
    // An event can be online and in a city at the same time: the form has no box for that city, so it stays as it is
    if (form.format === 'online' && isOnline(event)) sent.location = event.location ?? undefined;
    save.mutate(sent, { onSuccess: () => setOpen(false) });
  };

  return (
    <Dialog open={open} onOpenChange={handleOpen}>
      <DialogTrigger asChild>{children}</DialogTrigger>
      <DialogContent className="sm:max-w-[540px] max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Change this event</DialogTitle>
          <DialogDescription>
            {over
              ? 'This event is over, so nobody gets a notification.'
              : 'People who registered get a notification when the date, the time, the place or the link changes.'}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <EventFields
            value={form}
            onChange={handleChange}
            past={over}
            minDate={over ? undefined : today()}
            maxDate={over ? today() : undefined}
            timezones={[...new Set([event.timezone, myTimezone(), 'UTC'])]}
          />
          <p className="text-sm text-muted-foreground" role="status">
            {changed && !over && (NEWS.some(differs)
              ? 'When you save, everyone who registered gets a notification.'
              : 'Nobody gets a notification about this change.')}
          </p>
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={() => handleOpen(false)}>Close</Button>
            <Button type="submit" className="gap-2 cursor-pointer" disabled={!ready}>
              {save.isPending && <Loader2 size={16} className="animate-spin" />} Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
