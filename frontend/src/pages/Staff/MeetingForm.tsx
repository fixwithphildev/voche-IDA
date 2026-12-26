import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, ExternalLink, Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { staffService, type CalendarEntry, type Meeting, type MeetingValues, type NewsAudience } from '../../services/staffService';
import { DecisionDialog } from '../Admin/AdminParts';
import { drafts, fullDay, whoReads, type Draft } from './meetingText';
import PickOne from './PickOne';
import PickPeople from './PickPeople';
import { problemOf } from './SignBox';
import { audienceChoices, audienceKey, STAFF_KEY, today } from './staffRoles';

type Long = 'agenda' | 'minutes' | 'decisions';
const LONG: { name: Long; label: string; hint?: string; rows: number; most: number }[] = [
  { name: 'agenda', label: 'Agenda', hint: 'One point on each line. You can write it before the meeting.', rows: 4, most: 5000 },
  { name: 'minutes', label: 'Notes', rows: 12, most: 20000 },
  { name: 'decisions', label: 'What was decided', hint: 'One decision on each line.', rows: 4, most: 5000 },
];

/** Write the notes of a meeting, or change them. The text is kept while someone looks at another tab. */
export default function MeetingForm({ notes, entry, places, email, where, onSaved, onCancel }: {
  /** The notes to change */
  notes?: Meeting;
  /** The meeting on the calendar the new notes are of */
  entry?: CalendarEntry;
  places: NewsAudience[]; email: string; where: Record<string, string>;
  onSaved: (id: string) => void; onCancel: () => void;
}) {
  const queryClient = useQueryClient();
  const key = `${email} ${notes?.id ?? (entry ? `${entry.id} ${entry.day}` : 'new')}`;
  const [start] = useState<Draft>(() => ({
    values: {
      title: notes?.title ?? entry?.title ?? '', held_on: notes?.held_on ?? entry?.day ?? today(), people: notes?.people.map(p => p.staff_id) ?? [],
      guests: notes?.guests ?? '', link: notes?.link ?? '', agenda: notes?.agenda ?? '', minutes: notes?.minutes ?? '', decisions: notes?.decisions ?? '',
    },
    place: places.length === 1 ? audienceKey(places[0]) : '', version: notes?.version, where,
  }));
  const [draft, setDraft] = useState<Draft>(() => drafts.get(key) ?? start);
  const [leaving, setLeaving] = useState(false);
  const { values } = draft;
  const written = JSON.stringify([draft.values, draft.place]) !== JSON.stringify([start.values, start.place]);
  const done = useRef(false);
  useEffect(() => {
    if (done.current) return;
    if (written) drafts.set(key, draft); else drafts.delete(key);
  }, [key, draft, written]);
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (written && !done.current) e.preventDefault(); };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [written]);
  const change = (some: Partial<MeetingValues>) => setDraft(now => ({ ...now, values: { ...now.values, ...some } }));
  const finish = () => { done.current = true; drafts.delete(key); };

  const place = notes ?? entry ?? places.find(p => audienceKey(p) === draft.place);
  const people = useQuery({
    queryKey: [...STAFF_KEY, 'meeting-people', place?.org_id ?? '', place?.department_id ?? ''], queryFn: () => staffService.meetingPeople(place!), enabled: !!place,
  });
  const save = useMutation({
    mutationFn: () => notes
      ? staffService.editMeeting(notes.id, { ...values, version: draft.version! })
      : staffService.addMeeting({ ...values, org_id: place!.org_id ?? null, department_id: place!.department_id ?? null, calendar_id: entry?.id ?? null }),
    onSuccess: saved => {
      finish();
      queryClient.setQueryData([...STAFF_KEY, 'meeting', saved.id], saved);
      for (const list of ['meetings', 'calendar', 'tasks']) queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, list] });
      toast.success(notes ? 'The notes are up to date' : 'The notes are saved');
      onSaved(saved.id);
    },
    // It is shown on the page. When someone else was faster: with their notes
    onError: err => { if (notes && (err as { status?: number }).status === 409) queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'meeting', notes.id] }); },
  });

  // Someone else saved these notes while this text was being written
  const outdated = !!notes && draft.version !== notes.version;
  const tooLong = LONG.filter(l => values[l.name].length > l.most);
  const missing = !values.title.trim() || !values.held_on || !place;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !tooLong.length && !outdated && !save.isPending) save.mutate(); };
  const cancel = () => { if (written) setLeaving(true); else onCancel(); };

  return (
    <section className="space-y-6 max-w-3xl">
      <header className="space-y-1">
        <h2 className="text-xl font-semibold break-words">{notes ? 'Change the meeting notes' : entry ? `Notes of “${entry.title}”` : 'Write meeting notes'}</h2>
        <p className="text-sm text-muted-foreground break-words">
          {place ? `${whoReads(place)} Leave out what is private.` : 'Choose first who the meeting is for. They can read the notes.'}
        </p>
      </header>

      {outdated && (
        <Card className="p-5 flex flex-col gap-3 border-primary-color/40 bg-primary-color/5" role="alert">
          <p className="flex gap-2.5 text-sm">
            <AlertTriangle size={18} className="shrink-0 text-primary-color" aria-hidden />
            <span>{notes.edited_by_name ?? 'Someone else'} has changed these notes while you were writing. Copy what you wrote, start again from the newest notes, and add it there.</span>
          </p>
          <div className="flex flex-wrap gap-2">
            <Button asChild size="sm" variant="outline"><a href={`/staff?tab=meetings&meeting=${notes.id}`} target="_blank" rel="noopener noreferrer"><ExternalLink /> See the newest notes</a></Button>
            <Button size="sm" variant="outline" onClick={() => setLeaving(true)}>Start again from them</Button>
          </div>
        </Card>
      )}

      <Card className="p-5">
        <form onSubmit={submit} className="space-y-5">
          {!notes && !entry && (
            <PickOne
              id="meeting-place" label="For" none="Choose who the meeting is for" value={draft.place} options={audienceChoices(places)}
              onChange={chosen => setDraft(now => ({ ...now, place: chosen, values: { ...now.values, people: [] } }))}
            />
          )}
          <div className="grid gap-5 sm:grid-cols-[minmax(0,1fr)_12rem]">
            <div className="space-y-2">
              <Label htmlFor="meeting-title">Meeting</Label>
              <Input id="meeting-title" value={values.title} onChange={e => change({ title: e.target.value })} maxLength={200} required autoComplete="off" />
            </div>
            <div className="space-y-2">
              <Label htmlFor="meeting-day">Day</Label>
              <Input id="meeting-day" type="date" value={values.held_on} onChange={e => change({ held_on: e.target.value })} required disabled={!!entry} />
            </div>
          </div>
          {(entry || notes?.calendar_id) && (
            <p className="text-sm text-muted-foreground -mt-2">It is on the calendar{entry && ` on ${fullDay(entry.day)}`}. If it moves to another day, change it there.</p>
          )}
          <PickPeople
            id="meeting-people" label="Who was there" chosen={values.people} onChange={chosen => change({ people: chosen })}
            choices={people.data ?? []} known={notes?.people} all={place && (place.department_id ? `in ${place.department_name}` : place.org_id ? `at ${place.body_name}` : 'in every body')}
            waiting={!place ? 'Choose first who the meeting is for' : people.isLoading ? 'Loading…' : undefined} nobody="Everyone is on the list"
            hint="Before the meeting: who will come."
          />
          <div className="space-y-2">
            <Label htmlFor="meeting-guests">Guests</Label>
            <Input id="meeting-guests" value={values.guests} onChange={e => change({ guests: e.target.value })} maxLength={500} autoComplete="off" aria-describedby="meeting-guests-hint" />
            <p id="meeting-guests-hint" className="text-sm text-muted-foreground">People who are not in the list above.</p>
          </div>
          {LONG.map(l => {
            const over = values[l.name].length - l.most;
            return (
              <div key={l.name} className="space-y-2">
                <Label htmlFor={`meeting-${l.name}`}>{l.label}</Label>
                <Textarea
                  id={`meeting-${l.name}`} value={values[l.name]} onChange={e => change({ [l.name]: e.target.value })} rows={l.rows} aria-invalid={over > 0}
                  aria-describedby={over > 0 ? `meeting-${l.name}-long` : l.hint ? `meeting-${l.name}-hint` : undefined}
                />
                {over > 0 ? <p id={`meeting-${l.name}-long`} className="text-sm text-destructive">This text is {over.toLocaleString('en-GB')} characters too long. Put the whole text in a document and add its link.</p>
                  : l.hint && <p id={`meeting-${l.name}-hint`} className="text-sm text-muted-foreground">{l.hint}</p>}
              </div>
            );
          })}
          <div className="space-y-2">
            <Label htmlFor="meeting-link">Link</Label>
            <Input id="meeting-link" type="url" value={values.link} onChange={e => change({ link: e.target.value })} maxLength={500} placeholder="https://" autoComplete="off" aria-describedby="meeting-link-hint" />
            <p id="meeting-link-hint" className="text-sm text-muted-foreground">The slides, a recording or a document.</p>
          </div>
          {!notes && <p className="text-sm text-muted-foreground">Save the notes first. Then you add what has to be done, by whom and by when.</p>}
          {outdated ? <p className="text-sm text-destructive">Not saved. Someone else has changed these notes: see the top of this page.</p> : problemOf(save.error).map(problem => <p key={problem} role="alert" className="text-sm text-destructive break-words">{problem}</p>)}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={missing || tooLong.length > 0 || outdated || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} Save the notes</Button>
            <Button type="button" variant="ghost" onClick={cancel} disabled={save.isPending}>Cancel</Button>
          </div>
        </form>
      </Card>

      <DecisionDialog
        config={leaving ? {
          title: 'Throw away what you wrote?', description: 'What you wrote since the last time it was saved is gone, and can\'t be brought back.',
          confirmLabel: 'Throw it away', destructive: true, reason: 'none',
        } : null}
        pending={false} onCancel={() => setLeaving(false)} onConfirm={() => { finish(); onCancel(); }}
      />
    </section>
  );
}
