import { useEffect, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, ListChecks, NotebookPen, Pencil, Plus, Search } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Checkbox } from '../../components/ui/checkbox';
import { Input } from '../../components/ui/input';
import { staffService, type MeetingRow, type NewsAudience, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { ItemList } from './ActionItems';
import MeetingLink from './MeetingLink';
import MeetingForm from './MeetingForm';
import MeetingPage from './MeetingPage';
import { drafts } from './meetingText';
import PickOne from './PickOne';
import { dayText, newsFor, shortName, STAFF_KEY, today } from './staffRoles';
import ViewSwitch from './ViewSwitch';

/** The meeting notes I can read, what still has to be done after them, and a place to write new ones. */
export default function StaffMeetings({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const go = (where: Record<string, string> = {}, replace = false) => {
    setParams({ tab: 'meetings', ...where }, { replace });
    if (!replace || where.meeting) window.scrollTo({ top: 0 });
  };
  const [meeting, write, entry, day] = ['meeting', 'write', 'entry', 'day'].map(name => params.get(name));
  if (meeting) {
    return (
      <MeetingPage
        key={meeting} id={meeting} email={me.email} editing={write === '1'}
        onEdit={() => go({ meeting, write: '1' })} onRead={() => go({ meeting }, true)} onBack={() => go()}
      />
    );
  }
  const written = { onSaved: (id: string) => go({ meeting: id }, true), onCancel: () => go({}, true) };
  if (write && entry && day) return <FromCalendar key={`${entry} ${day}`} id={entry} day={day} email={me.email} {...written} />;
  if (write) return <NewNotes email={me.email} {...written} />;
  return <List me={me} view={params.get('show') === 'items' ? 'items' : 'meetings'} go={go} />;
}

interface Writing { email: string; onSaved: (id: string) => void; onCancel: () => void }

function NewNotes({ email, onSaved, onCancel }: Writing) {
  const list = useQuery({ queryKey: [...STAFF_KEY, 'meetings', ''], queryFn: () => staffService.meetings('') });
  if (list.isLoading) return <LoadingCards />;
  if (!list.data) return <NotLoaded />;
  return <MeetingForm places={list.data.places} email={email} where={{ write: 'new' }} onSaved={onSaved} onCancel={onCancel} />;
}

/** The meeting on the calendar says what it is and who it is for. */
function FromCalendar({ id, day, ...writing }: Writing & { id: string; day: string }) {
  const found = useQuery({ queryKey: [...STAFF_KEY, 'calendar', day, day], queryFn: () => staffService.calendar(day, day), staleTime: 0 });
  const entry = found.data?.entries.find(e => e.id === id && e.day === day);
  const { onSaved } = writing;
  const started = entry?.notes_id;
  // Someone else was faster: go to their notes
  useEffect(() => { if (started) onSaved(started); }, [started]); // eslint-disable-line react-hooks/exhaustive-deps
  if (found.isLoading || started) return <LoadingCards />;
  if (!found.data) return <NotLoaded />;
  if (!entry?.can_write_notes) {
    return <EmptyState icon={<AlertTriangle size={22} />} title="You can't write notes here" text="The meeting isn't on the calendar on this day any more, or it is for other people." />;
  }
  return <MeetingForm entry={entry} places={[]} where={{ write: 'new', entry: id, day }} {...writing} />;
}

const NotLoaded = () => <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the meeting notes" text="Check your connection and try again." />;

function List({ me, view, go }: { me: StaffMe; view: 'meetings' | 'items'; go: (where?: Record<string, string>, replace?: boolean) => void }) {
  const [search, setSearch] = useState('');
  const [asked, setAsked] = useState('');
  const [bodyId, setBodyId] = useState('');
  const [onlyMine, setOnlyMine] = useState(false);
  useEffect(() => {
    const wait = setTimeout(() => setAsked(search.trim()), 300);
    return () => clearTimeout(wait);
  }, [search]);
  const list = useQuery({
    queryKey: [...STAFF_KEY, 'meetings', asked], queryFn: () => staffService.meetings(asked), staleTime: 0, placeholderData: keepPreviousData,
  });
  if (list.isLoading) return <LoadingCards />;
  if (!list.data) return <NotLoaded />;

  const { meetings, items, more, places } = list.data;
  const severalBodies = me.bodies.length > 1;
  const shown = meetings.filter(m => !bodyId || m.org_id === bodyId);
  const ahead = shown.filter(m => m.held_on > today()).reverse();  // the next one first
  const before = shown.filter(m => m.held_on <= today());
  const shownItems = items.filter(i => !onlyMine || i.is_mine);
  const unsaved = [...drafts].filter(([key]) => key.startsWith(`${me.email} `));
  const rows = (found: MeetingRow[]) => (
    <Card className="p-0 gap-0 overflow-hidden">
      <ul className="divide-y divide-[hsl(var(--border))]">
        {found.map(m => <li key={m.id}><Row meeting={m} severalBodies={severalBodies} onOpen={() => go({ meeting: m.id })} /></li>)}
      </ul>
    </Card>
  );

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <ViewSwitch
          views={[{ id: 'meetings', label: 'Meetings' }, { id: 'items', label: 'Action items' }]} view={view} label="What to show"
          onChange={show => go(show === 'items' ? { show } : {}, true)}
        />
        {places.length > 0 && <Button className="w-full sm:w-auto" onClick={() => go({ write: 'new' })}><Plus /> Write notes</Button>}
      </div>

      {unsaved.map(([key, draft]) => (
        <Card key={key} className="p-4 flex flex-row flex-wrap items-center justify-between gap-3 border-primary-color/40 bg-primary-color/5">
          <p className="text-sm break-words min-w-0">Not saved yet: <strong>{draft.values.title.trim() || 'notes without a title'}</strong>{draft.values.held_on && `, ${dayText(draft.values.held_on)}`}</p>
          <Button size="sm" variant="outline" onClick={() => go(draft.where)}><Pencil /> Go on writing</Button>
        </Card>
      ))}

      {view === 'items' ? (
        items.length === 0 ? (
          <EmptyState icon={<ListChecks size={22} />} title="Nothing is open" text="What people have to do after a meeting is here until they say it is done." />
        ) : (
          <>
            <label className="flex items-center gap-2.5 text-sm cursor-pointer min-h-9 w-fit">
              <Checkbox checked={onlyMine} onCheckedChange={on => setOnlyMine(on === true)} /> Only mine
            </label>
            {shownItems.length === 0 ? <EmptyState icon={<ListChecks size={22} />} title="Nothing is open for you" text="You have done everything from the meetings." />
              : <ItemList items={shownItems} about={MeetingLink} />}
          </>
        )
      ) : meetings.length === 0 && !asked ? (
        <EmptyState
          icon={<NotebookPen size={22} />} title="No meeting notes yet"
          text="Write down what was said and decided, and who does what. For a meeting on the calendar you can also start there."
        />
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-3">
            <div className="relative w-full sm:w-80">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input value={search} onChange={e => setSearch(e.target.value)} maxLength={100} placeholder="Search for a word or a person" aria-label="Search the meeting notes" className="pl-9" />
            </div>
            {severalBodies && (
              <div className="w-full sm:w-56">
                <PickOne id="meetings-body" label="Body" none="All bodies" value={bodyId} onChange={setBodyId} options={me.bodies.map(b => ({ id: b.org_id, name: shortName(b) }))} />
              </div>
            )}
          </div>
          {shown.length === 0 && <EmptyState icon={<Search size={22} />} title="No notes found" text={bodyId ? 'Try other words, or choose all bodies.' : 'Try other words.'} />}
          {ahead.length > 0 && <div className="space-y-3"><h2 className="text-lg font-semibold">Coming up</h2>{rows(ahead)}</div>}
          {before.length > 0 && <div className="space-y-3">{ahead.length > 0 && <h2 className="text-lg font-semibold">Before</h2>}{rows(before)}</div>}
          {more && <p className="text-sm text-muted-foreground">These are the newest {meetings.length}. Search for a word or a person to find older ones.</p>}
        </>
      )}
    </section>
  );
}

/** The whole row opens the notes. */
function Row({ meeting: m, severalBodies, onOpen }: { meeting: MeetingRow; severalBodies: boolean; onOpen: () => void }) {
  return (
    <div className="relative p-4 grid gap-x-5 gap-y-2 md:grid-cols-[7.5rem_minmax(0,1fr)_auto] md:items-start transition-colors hover:bg-muted/40">
      <span className="text-sm font-medium">{dayText(m.held_on)}</span>
      <div className="min-w-0 space-y-0.5">
        <button type="button" onClick={onOpen} className="text-left font-semibold leading-snug break-words cursor-pointer hover:text-primary-color after:absolute after:inset-0">{m.title}</button>
        <p className="text-sm text-muted-foreground break-words">{forWhom(m, severalBodies)} · by {m.author_name ?? 'the IT department'}</p>
      </div>
      <div className="flex flex-wrap gap-1.5 empty:hidden">
        {!m.has_minutes && <ToneBadge tone="gray">Only the agenda</ToneBadge>}
        {m.open_items > 0 && <ToneBadge tone="amber">{m.open_items} to do</ToneBadge>}
      </div>
    </div>
  );
}
const forWhom = (m: NewsAudience, severalBodies: boolean) => (m.org_id ? newsFor(m, severalBodies) : 'Everyone');
