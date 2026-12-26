import { useMemo, useState } from 'react';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, CalendarPlus, ChevronLeft, ChevronRight, ExternalLink, FolderKanban, HandCoins, ListChecks, NotebookPen, Pencil, Plus, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type CalendarEntry, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards } from '../Admin/AdminParts';
import { useDialogClasses } from '../Admin/adminUtils';
import CalendarDialog from './CalendarDialog';
import {
  addDays, addMonths, ALL_KINDS, clock, googleLink, inOneDay, KINDS, longDay, monthDays, monthName, myTimeZone, onMyDays, repeatText, shortDay, titleOf,
} from './calendarDays';
import PickOne from './PickOne';
import { dayText, newsFor, shortName, STAFF_KEY, today } from './staffRoles';

type Kind = CalendarEntry['kind'];
/** With the days it is on for me. */
type Shown = CalendarEntry & { first: string; last: string };

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const FIT = 3; // in one day of the month

/** Meetings, deadlines, events, days off, who is away, the tasks that are due, and the deadlines of my calls for proposals and projects. */
export default function StaffCalendar({ me, onOpenTask, onOpenCall, onOpenProject, onOpenNotes }: {
  me: StaffMe; onOpenTask: (id: string) => void; onOpenCall: (id: string) => void; onOpenProject: (id: string) => void;
  /** The notes of a meeting, or a place to start them */
  onOpenNotes: (entry: CalendarEntry) => void;
}) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [day, setDay] = useState(today);
  const month = day.slice(0, 7);
  const [bodyId, setBodyId] = useState('');
  const [hidden, setHidden] = useState<Kind[]>([]);
  const [open, setOpen] = useState<CalendarEntry | 'new' | null>(null);
  const [removing, setRemoving] = useState<CalendarEntry | null>(null);
  const days = useMemo(() => monthDays(month), [month]);
  // Four more weeks, for what is coming up
  const [first, last] = [days[0], addDays(days[days.length - 1], 28)];
  const calendar = useQuery({
    queryKey: [...STAFF_KEY, 'calendar', first, last], queryFn: () => staffService.calendar(first, last), placeholderData: keepPreviousData, staleTime: 0,
  });

  const entries = useMemo<Shown[]>(() => (calendar.data?.entries ?? [])
    .map(e => ({ ...e, ...onMyDays(e) })).sort((a, b) => a.first.localeCompare(b.first) || inOneDay(a, b)), [calendar.data]);
  const remove = useMutation({
    mutationFn: ({ entry, only }: { entry: CalendarEntry; only: boolean }) => staffService.removeFromCalendar(entry.id, only ? entry.day : undefined),
    onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'calendar'] }); toast.success('It is off the calendar'); },
    onError: (err) => handleError(err, 'It could not be removed.'),
    onSettled: () => setRemoving(null),
  });

  if (calendar.isLoading) return <LoadingCards />;
  if (!calendar.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the calendar" text="Check your connection and try again." />;

  const { audiences, can_be_away } = calendar.data;
  const shown = entries.filter(e => !hidden.includes(e.kind) && (!bodyId || !e.org_ids.length || e.org_ids.includes(bodyId)));
  const on = (d: string) => shown.filter(e => e.first <= d && d <= e.last).sort(inOneDay);
  const coming = shown.filter(e => e.first > day).slice(0, 5);
  const severalBodies = me.bodies.length > 1;
  /** What was just saved, also when it was filtered out. */
  const show = (saved: CalendarEntry) => {
    if (open === 'new' || !saved.repeats) setDay(onMyDays(saved).first);
    setHidden(hidden.filter(kind => kind !== saved.kind));
    if (saved.org_ids.length && !saved.org_ids.includes(bodyId)) setBodyId('');
  };
  const turn = (count: number) => {
    const start = addMonths(`${month}-01`, count);
    setDay(today().startsWith(start.slice(0, 7)) ? today() : start);
  };

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" className="h-10 w-10 p-0" onClick={() => turn(-1)} aria-label="The month before"><ChevronLeft /></Button>
          <Button variant="outline" size="sm" className="h-10 w-10 p-0" onClick={() => turn(1)} aria-label="The next month"><ChevronRight /></Button>
          <h2 className="text-xl font-semibold px-1 min-w-40" aria-live="polite">{monthName(`${month}-01`)}</h2>
          {day !== today() && <Button variant="outline" size="sm" className="h-10" onClick={() => setDay(today())}>Today</Button>}
        </div>
        <div className="flex flex-wrap items-end gap-3 w-full sm:w-auto">
          {severalBodies && (
            <div className="w-full sm:w-52">
              <PickOne
                id="calendar-body" label="What a body sees" none="All bodies" value={bodyId} onChange={setBodyId}
                options={me.bodies.map(b => ({ id: b.org_id, name: shortName(b) }))}
              />
            </div>
          )}
          {(audiences.length > 0 || can_be_away) && (
            <Button className="w-full sm:w-auto" onClick={() => setOpen('new')}><Plus /> {audiences.length > 0 ? 'Add' : "I'm away"}</Button>
          )}
        </div>
      </div>

      <div className="flex flex-wrap gap-2" role="group" aria-label="What is on the calendar">
        {ALL_KINDS.map(kind => {
          const { icon: Icon, many, tone } = KINDS[kind];
          const off = hidden.includes(kind);
          return (
            <button
              key={kind} type="button" aria-pressed={!off} onClick={() => setHidden(off ? hidden.filter(k => k !== kind) : [...hidden, kind])}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 min-h-10 md:min-h-0 text-xs font-semibold cursor-pointer border ${
                off ? 'border-[hsl(var(--border))] text-muted-foreground line-through' : `border-transparent ${tone}`}`}
            >
              <Icon size={13} aria-hidden /> {many}
            </button>
          );
        })}
      </div>

      <div className={`grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px] items-start ${calendar.isPlaceholderData ? 'opacity-60' : ''}`} aria-busy={calendar.isPlaceholderData}>
        <div className="space-y-2">
          <Card className="overflow-hidden p-0">
            <div className="grid grid-cols-7 border-b border-[hsl(var(--border))]" aria-hidden>
              {WEEKDAYS.map(name => <span key={name} className="py-2 text-center text-xs font-semibold text-muted-foreground">{name}</span>)}
            </div>
            <div className="grid grid-cols-7 gap-px bg-[hsl(var(--border))]">
              {days.map(d => <MonthDay key={d} day={d} entries={on(d)} outside={!d.startsWith(month)} chosen={d === day} onChoose={() => setDay(d)} />)}
            </div>
          </Card>
          <p className="text-sm text-muted-foreground">Times are in your time zone, {myTimeZone()}.</p>
        </div>

        <div className="space-y-6">
          <div className="space-y-3">
            <h3 className="font-semibold text-lg" aria-live="polite">{longDay(day)}{day === today() && ' · today'}</h3>
            {on(day).length === 0 ? <p className="text-muted-foreground">{calendar.isPlaceholderData ? 'Loading…' : 'Nothing on this day.'}</p> : (
              <ul className="space-y-3">
                {on(day).map(e => (
                  <li key={`${e.id}${e.day}`}>
                    <Entry
                      entry={e} severalBodies={severalBodies} onEdit={() => setOpen(e)} onRemove={() => setRemoving(e)} onOpen={() => (e.kind === 'funding' ? onOpenCall : e.kind === 'project' ? onOpenProject : onOpenTask)(e.id)}
                      onNotes={() => onOpenNotes(e)}
                    />
                  </li>
                ))}
              </ul>
            )}
          </div>
          {coming.length > 0 && (
            <div className="space-y-2">
              <h3 className="font-semibold">{day === today() ? 'Coming up' : 'After that'}</h3>
              <ul className="space-y-1 -mx-2">
                {coming.map(e => {
                  const Icon = KINDS[e.kind].icon;
                  return (
                    <li key={`${e.id}${e.day}`}>
                      <button type="button" onClick={() => setDay(e.first)} className="w-full text-left flex items-start gap-3 rounded-lg px-2 py-2 hover:bg-muted/40 cursor-pointer">
                        <span className={`shrink-0 mt-0.5 rounded-md p-1.5 ${KINDS[e.kind].tone}`}><Icon size={14} aria-hidden /></span>
                        <span className="min-w-0">
                          <span className="block text-sm font-medium break-words">{titleOf(e)}</span>
                          <span className="block text-sm text-muted-foreground">{when(e)}</span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </div>
      </div>

      {open && (
        <CalendarDialog
          key={open === 'new' ? 'new' : open.id} entry={open === 'new' ? null : open} day={day} audiences={audiences} canBeAway={can_be_away}
          onSaved={show} onClose={() => setOpen(null)}
        />
      )}
      {removing && <RemoveDialog entry={removing} pending={remove.isPending} onRemove={only => remove.mutate({ entry: removing, only })} onClose={() => setRemoving(null)} />}
    </section>
  );
}

/** "Tue, 12 Jan · 10:00 – 11:00", or "Tue, 12 Jan – Fri, 15 Jan". */
const when = (e: Shown) => [
  shortDay(e.first) + (e.last > e.first ? ` – ${shortDay(e.last)}` : ''),
  e.starts_at && e.ends_at && `${clock(e.starts_at)} – ${clock(e.ends_at)}`,
].filter(Boolean).join(' · ');

const notesText = (e: Shown) => e.notes_id ? 'Meeting notes' : e.first > today() ? 'Write the agenda' : 'Write notes';

function MonthDay({ day, entries, outside, chosen, onChoose }: { day: string; entries: Shown[]; outside: boolean; chosen: boolean; onChoose: () => void }) {
  const isToday = day === today();
  const fits = entries.length > FIT ? entries.slice(0, FIT - 1) : entries;
  return (
    <button
      type="button" onClick={onChoose} aria-pressed={chosen} aria-current={isToday ? 'date' : undefined}
      aria-label={`${longDay(day)}${entries.length ? `: ${entries.map(titleOf).join(', ')}` : ''}`}
      className={`relative min-w-0 min-h-14 md:min-h-28 p-1 flex flex-col gap-1 text-left cursor-pointer bg-card hover:bg-muted focus-visible:z-10 ${
        chosen ? 'z-[1] ring-2 ring-inset ring-primary-color' : ''}`}
    >
      <span className={`self-center md:self-start min-w-7 h-7 px-1 rounded-full text-sm flex items-center justify-center ${
        isToday ? 'bg-primary-color text-primary-foreground font-semibold' : outside ? 'text-muted-foreground' : 'font-medium'}`}
      >
        {Number(day.slice(8))}
      </span>
      {/* On a phone there is only room for a dot each */}
      <span className="flex md:hidden justify-center gap-0.5 flex-wrap">
        {entries.slice(0, 4).map(e => <span key={`${e.id}${e.day}`} className={`w-2 h-2 rounded-full ${KINDS[e.kind].tone} bg-current`} />)}
      </span>
      {fits.map(e => {
        const Icon = KINDS[e.kind].icon;
        return (
          <span key={`${e.id}${e.day}`} className={`hidden md:flex gap-1 rounded px-1.5 py-0.5 text-xs font-medium min-w-0 ${KINDS[e.kind].tone}`}>
            <Icon size={12} className="hidden xl:block shrink-0 mt-0.5" aria-hidden />
            <span className="line-clamp-2 break-words min-w-0">{e.kind === 'away' ? (e.is_mine ? 'You' : e.person_name) : titleOf(e)}</span>
          </span>
        );
      })}
      {entries.length > fits.length && <span className="hidden md:block px-1.5 text-xs text-muted-foreground">+{entries.length - fits.length} more</span>}
    </button>
  );
}

function Entry({ entry: e, severalBodies, onEdit, onRemove, onOpen, onNotes }: {
  entry: Shown; severalBodies: boolean; onEdit: () => void; onRemove: () => void; onOpen: () => void; onNotes: () => void;
}) {
  const { icon: Icon, tone } = KINDS[e.kind];
  const [away, task, call, project, title] = [e.kind === 'away', e.kind === 'task', e.kind === 'funding', e.kind === 'project', titleOf(e)];
  return (
    <Card className="p-4">
      <article className="space-y-2.5">
        <div className="flex items-start gap-3">
          <span className={`shrink-0 rounded-lg p-2 ${tone}`}><Icon size={16} aria-hidden /></span>
          <div className="min-w-0 space-y-0.5">
            <h4 className="font-semibold leading-snug break-words">{title}</h4>
            {(e.starts_at || e.last > e.first) && (
              <p className="text-sm">{e.starts_at && e.ends_at ? `${clock(e.starts_at)} – ${clock(e.ends_at)}` : `${shortDay(e.first)} – ${shortDay(e.last)}`}</p>
            )}
            {e.repeats && <p className="text-sm text-muted-foreground">{repeatText(e.repeats, e.starts_on)}{e.first !== e.day && ` in ${e.time_zone}`}{e.repeats_until && `, until ${dayText(e.repeats_until)}`}</p>}
            {!away && (
              <p className="text-sm text-muted-foreground break-words">
                {task ? (e.is_mine ? 'Your task is due' : 'This task is due') : call ? 'Deadline of a call for proposals that you look after' : project ? 'Deadline of a project that you work on' : `${KINDS[e.kind].label} for ${newsFor(e, severalBodies)}, added by ${e.author_name ?? 'the IT department'}`}
              </p>
            )}
          </div>
        </div>
        {e.text && <p className="text-sm break-words whitespace-pre-line">{e.text}</p>}
        {e.link && (
          <a href={e.link} target="_blank" rel="noopener noreferrer" className="text-sm text-primary hover:underline flex w-fit items-center gap-1.5 break-all">
            <ExternalLink size={14} className="shrink-0" aria-hidden /> {e.kind === 'meeting' ? 'Join the meeting' : e.link.replace(/^https?:\/\/(www\.)?/i, '').replace(/\/$/, '')}
          </a>
        )}
        <div className="flex flex-wrap gap-2 empty:hidden">
          {task && <Button variant="outline" size="sm" onClick={onOpen} aria-label={`Open the task: ${title}`}><ListChecks /> Open the task</Button>}
          {call && <Button variant="outline" size="sm" onClick={onOpen} aria-label={`Open the call: ${title}`}><HandCoins /> Open the call</Button>}
          {project && <Button variant="outline" size="sm" onClick={onOpen} aria-label={`Open the project: ${title}`}><FolderKanban /> Open the project</Button>}
          {(e.notes_id || e.can_write_notes) && (
            <Button variant="outline" size="sm" onClick={onNotes} aria-label={`${notesText(e)}: ${title}`}><NotebookPen /> {notesText(e)}</Button>
          )}
          {e.can_edit && <Button variant="outline" size="sm" onClick={onEdit} aria-label={`Change: ${title}`}><Pencil /> Change</Button>}
          {e.can_edit && <Button variant="outline" size="sm" onClick={onRemove} aria-label={`Remove: ${title}`} title="Remove"><Trash2 /></Button>}
          {!task && !away && (
            <Button asChild variant="outline" size="sm" title="A copy: what changes here later doesn't change there">
              <a href={googleLink(e)} target="_blank" rel="noopener noreferrer" aria-label={`Add to Google Calendar: ${title}`}><CalendarPlus /> Google Calendar</a>
            </Button>
          )}
        </div>
      </article>
    </Card>
  );
}

/** Of what repeats, only one can go too. */
function RemoveDialog({ entry: e, pending, onRemove, onClose }: { entry: CalendarEntry; pending: boolean; onRemove: (only: boolean) => void; onClose: () => void }) {
  const classes = useDialogClasses();
  return (
    <Dialog open onOpenChange={open => { if (!open && !pending) onClose(); }}>
      <DialogContent className={`sm:max-w-[480px] border shadow-xl ${classes.content}`}>
        <DialogHeader>
          <DialogTitle className="break-words pr-6">{e.kind === 'away' ? 'Remove this time away?' : `Remove "${titleOf(e)}"?`}</DialogTitle>
          <DialogDescription className={classes.muted}>
            {e.repeats ? `It repeats. Remove only the one on ${longDay(e.day)}, or all of them, also those that have been. It can't be brought back.`
              : "It disappears for everyone, and it can't be brought back."}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="gap-2">
          <Button variant="ghost" onClick={onClose} disabled={pending}>Cancel</Button>
          {e.repeats && <Button variant="outline" onClick={() => onRemove(true)} disabled={pending}>Only this one</Button>}
          <Button variant="destructive" onClick={() => onRemove(false)} disabled={pending}>{e.repeats ? 'All of them' : 'Remove'}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
