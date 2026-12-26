import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type CalendarEntry, type CalendarKind, type CalendarRepeats, type CalendarValues, type NewsAudience } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import { KINDS, LASTS, myTimeZone, repeatText, REPEATS } from './calendarDays';
import PickOne from './PickOne';
import { alsoSees, audienceChoices, audienceKey, dayText, newsFor, STAFF_KEY } from './staffRoles';

const FOR_OTHERS: CalendarKind[] = ['meeting', 'deadline', 'event', 'day_off'];
const HINTS: Partial<Record<CalendarKind, string>> = {
  day_off: 'A day when nobody who sees it works, such as a public holiday.',
  away: "Your colleagues see that you are away, but not why. It doesn't ask anyone for leave.",
};

/** An hour later on the same day: "10:30" after "09:30". */
const hourLater = (time: string) => time < '23:00' ? `${String(Number(time.slice(0, 2)) + 1).padStart(2, '0')}${time.slice(2, 5)}` : '23:59';

/** Put something on the calendar, or change it. What it is and who sees it stay the same. */
export default function CalendarDialog({ entry, day, audiences, canBeAway, onSaved, onClose }: {
  entry: CalendarEntry | null;
  /** To begin with */
  day: string;
  audiences: NewsAudience[]; canBeAway: boolean;
  onSaved: (saved: CalendarEntry) => void; onClose: () => void;
}) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const kinds: CalendarKind[] = [...(audiences.length ? FOR_OTHERS : []), ...(canBeAway ? ['away' as const] : [])];
  const [kind, setKind] = useState<CalendarKind>(entry && entry.kind !== 'task' ? entry.kind : kinds[0]);
  const [seenBy, setSeenBy] = useState(audiences.length === 1 ? audienceKey(audiences[0]) : '');
  const [values, setValues] = useState<CalendarValues>({
    title: entry?.title ?? '', text: entry?.text ?? '', link: entry?.link ?? '',
    starts_on: entry?.starts_on ?? day, ends_on: entry?.last_day ?? day,
    start_time: entry?.start_time?.slice(0, 5) ?? '10:00', end_time: entry?.end_time?.slice(0, 5) ?? '11:00', time_zone: entry?.time_zone ?? myTimeZone(),
    repeats: entry?.repeats ?? null, repeats_until: entry?.repeats_until ?? null,
  });
  const change = (changes: Partial<CalendarValues>) => setValues(v => ({ ...v, ...changes }));
  const audience = audiences.find(a => audienceKey(a) === seenBy);
  const [away, meeting, lasts, canRepeat] = [kind === 'away', kind === 'meeting', LASTS.includes(kind), REPEATS.includes(kind)];
  const start = values.starts_on;

  const save = useMutation({
    mutationFn: () => {
      const mine = { ...values, link: values.link.trim(), ends_on: lasts ? values.ends_on || null : null, repeats_until: values.repeats ? values.repeats_until || null : null };
      return entry ? staffService.editCalendar(entry.id, mine)
        : staffService.addToCalendar({ ...mine, kind, org_id: away ? null : audience?.org_id ?? null, department_id: away ? null : audience?.department_id ?? null });
    },
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'calendar'] });
      toast.success(entry ? 'The calendar is up to date' : 'It is on the calendar');
      onSaved(saved);
      onClose();
    },
    onError: (err) => handleError(err, 'It could not be saved.'),
  });

  const wrong = lasts && values.ends_on && values.ends_on < start ? 'The last day is before the first.'
    : meeting && values.start_time && values.end_time && values.end_time <= values.start_time ? 'The end has to be after the start.'
    : canRepeat && values.repeats && values.repeats_until && values.repeats_until < start ? 'It stops before the first day.' : undefined;
  const missing = !start || !!wrong || (!away && !values.title.trim()) || (!entry && !away && !audience) || (meeting && !(values.start_time && values.end_time));
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };
  const optional = <span className={`font-normal ${classes.muted}`}>(optional)</span>;

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[560px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle className="break-words pr-6">
              {entry ? (away ? (entry.is_mine ? 'When you are away' : `When ${entry.person_name} is away`) : `Change the ${KINDS[kind].label.toLowerCase()}`) : kinds.length > 1 ? 'Add to the calendar' : "I'm away"}
            </DialogTitle>
            <DialogDescription className={classes.muted}>
              {entry?.repeats ? `For ${newsFor(entry, true)}. This changes all of them, from ${dayText(entry.starts_on)} on.`
                : entry && away && !entry.is_mine ? `Colleagues see that ${entry.person_name} is away, but not why.`
                : entry && !away ? `For ${newsFor(entry, true)}. To add it for others, remove it and add it again.`
                : HINTS[kind] ?? 'It is there at once for those who see it, with your name.'}
            </DialogDescription>
          </DialogHeader>

          {!entry && kinds.length > 1 && (
            <fieldset>
              <legend className="text-sm font-medium mb-2">What</legend>
              <div className="flex flex-wrap gap-2">
                {kinds.map(k => {
                  const Icon = KINDS[k].icon;
                  return (
                    <label
                      key={k}
                      className={`flex items-center gap-1.5 rounded-full border px-3 py-1.5 min-h-10 md:min-h-0 text-sm font-medium cursor-pointer has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring ${
                        kind === k ? 'bg-primary-color text-primary-foreground border-primary-color' : 'border-[hsl(var(--border))]'}`}
                    >
                      <input type="radio" name="calendar-kind" value={k} checked={kind === k} onChange={() => setKind(k)} className="sr-only" />
                      <Icon size={14} aria-hidden /> {KINDS[k].label}
                    </label>
                  );
                })}
              </div>
            </fieldset>
          )}
          {!away && (
            <>
              {!entry && (
                <PickOne
                  id="calendar-audience" label="For" none="Choose who sees it" value={seenBy} onChange={setSeenBy}
                  options={audienceChoices(audiences)} hint={audience && alsoSees(audience)}
                />
              )}
              <div className="space-y-2">
                <Label htmlFor="calendar-title">Title</Label>
                <Input id="calendar-title" value={values.title} onChange={e => change({ title: e.target.value })} maxLength={200} required autoComplete="off" />
              </div>
            </>
          )}

          <div className={`grid gap-3 ${meeting ? 'grid-cols-2 sm:grid-cols-[1fr_auto_auto]' : lasts ? 'sm:grid-cols-2' : ''}`}>
            <div className={`space-y-2 min-w-0 ${meeting ? 'col-span-2 sm:col-span-1' : ''}`}>
              <Label htmlFor="calendar-start">{lasts ? 'First day' : values.repeats && canRepeat ? 'First time' : 'Day'}</Label>
              <Input
                id="calendar-start" type="date" value={start} min="2020-01-01" max="2100-12-31" required
                onChange={e => change({ starts_on: e.target.value, ...(values.ends_on && values.ends_on < e.target.value && { ends_on: e.target.value }) })}
              />
            </div>
            {lasts && (
              <div className="space-y-2 min-w-0">
                <Label htmlFor="calendar-end">Last day</Label>
                <Input id="calendar-end" type="date" value={values.ends_on ?? ''} min={start} max="2100-12-31" onChange={e => change({ ends_on: e.target.value })} />
              </div>
            )}
            {meeting && (
              <>
                <div className="space-y-2 min-w-0">
                  <Label htmlFor="calendar-from">From</Label>
                  <Input
                    id="calendar-from" type="time" value={values.start_time ?? ''} required aria-describedby="calendar-zone"
                    onChange={e => change({ start_time: e.target.value, ...(e.target.value && (values.end_time ?? '') <= e.target.value && { end_time: hourLater(e.target.value) }) })}
                  />
                </div>
                <div className="space-y-2 min-w-0">
                  <Label htmlFor="calendar-to">To</Label>
                  <Input id="calendar-to" type="time" value={values.end_time ?? ''} required aria-describedby="calendar-zone" onChange={e => change({ end_time: e.target.value })} />
                </div>
              </>
            )}
          </div>
          {meeting && (
            <p id="calendar-zone" className={`text-sm ${classes.muted} !mt-2`}>
              {values.time_zone === myTimeZone() ? `In your time zone, ${values.time_zone}. ` : `In the time zone where it was planned, ${values.time_zone}. `}
              Everyone sees it in their own.
            </p>
          )}

          {canRepeat && (
            <div className={values.repeats ? 'grid gap-3 sm:grid-cols-2' : ''}>
              <PickOne
                id="calendar-repeats" label="Repeats" none="Does not repeat" value={values.repeats ?? ''} onChange={v => change({ repeats: (v || null) as CalendarRepeats | null })}
                options={start ? (['week', 'two_weeks', 'month'] as const).map(r => ({ id: r, name: repeatText(r, start) })) : []}
              />
              {values.repeats && (
                <div className="space-y-2 min-w-0">
                  <Label htmlFor="calendar-until">Until {optional}</Label>
                  <Input id="calendar-until" type="date" value={values.repeats_until ?? ''} min={start} max="2100-12-31" onChange={e => change({ repeats_until: e.target.value })} />
                </div>
              )}
            </div>
          )}
          {!away && (
            <>
              <div className="space-y-2">
                <Label htmlFor="calendar-link">{meeting ? 'Link to join' : 'Link'} {optional}</Label>
                <Input id="calendar-link" type="url" value={values.link} onChange={e => change({ link: e.target.value })} maxLength={500} placeholder="https://" autoComplete="off" />
              </div>
              <div className="space-y-2">
                <Label htmlFor="calendar-text">Details {optional}</Label>
                <Textarea id="calendar-text" value={values.text} onChange={e => change({ text: e.target.value })} maxLength={2000} rows={3} />
              </div>
            </>
          )}
          <p role="alert" className="text-sm text-destructive empty:hidden">{wrong}</p>
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} {entry ? 'Save' : 'Add'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
