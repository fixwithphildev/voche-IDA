import { useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, ArrowLeft, ExternalLink, Pencil, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Meeting } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards } from '../Admin/AdminParts';
import { formatDate } from '../Admin/adminUtils';
import { AddItem, ItemList, type ItemActions } from './ActionItems';
import MeetingForm from './MeetingForm';
import MeetingLink from './MeetingLink';
import { fullDay, points, whoReads } from './meetingText';
import { newsFor, STAFF_KEY, today } from './staffRoles';

/** The notes of one meeting, and what has to be done after it. */
export default function MeetingPage({ id, email, editing, onEdit, onRead, onBack }: {
  id: string; email: string; editing: boolean; onEdit: () => void; onRead: () => void; onBack: () => void;
}) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [removing, setRemoving] = useState(false);
  const query = useQuery({ queryKey: [...STAFF_KEY, 'meeting', id], queryFn: () => staffService.meeting(id), staleTime: 0, retry: false });
  const remove = useMutation({
    mutationFn: () => staffService.removeMeeting(id),
    onSuccess: () => {
      toast.success('The notes are removed');
      onBack();
      queryClient.removeQueries({ queryKey: [...STAFF_KEY, 'meeting', id] });
      for (const list of ['meetings', 'calendar', 'tasks']) queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, list] });
    },
    onError: (err) => { handleError(err, 'The notes could not be removed.'); setRemoving(false); },
  });
  const back = <Button variant="ghost" size="sm" onClick={onBack} className="-ml-2"><ArrowLeft /> All meeting notes</Button>;

  if (query.isLoading) return <LoadingCards />;
  const n = query.data;
  if (!n) {
    const gone = (query.error as { status?: number } | null)?.status === 404;
    return (
      <div className="space-y-4">
        {back}
        <EmptyState
          icon={<AlertTriangle size={22} />} title={gone ? 'These notes are not here' : 'Could not load the notes'}
          text={gone ? 'They were removed, or they are for other people.' : 'Check your connection and try again.'}
        />
      </div>
    );
  }
  if (editing && n.can_edit) return <MeetingForm key={n.id} notes={n} places={[]} email={email} where={{ meeting: n.id, write: '1' }} onSaved={onRead} onCancel={onRead} />;

  const [agenda, decisions] = [points(n.agenda), points(n.decisions)];
  const there = [...n.people.map(p => p.full_name), ...(n.guests ? [n.guests] : [])].join(', ');
  const ahead = n.held_on > today();
  return (
    <section className="space-y-6 max-w-3xl">
      {back}
      <header className="space-y-3">
        <div className="space-y-1">
          <h2 className="text-xl font-semibold break-words">{n.title}</h2>
          <p className="text-sm text-muted-foreground break-words">{fullDay(n.held_on)} · {newsFor(n, true)}</p>
        </div>
        <div className="flex flex-wrap gap-2 empty:hidden">
          {n.link && <Button asChild size="sm"><a href={n.link} target="_blank" rel="noopener noreferrer"><ExternalLink /> Open the link</a></Button>}
          {n.can_edit && <Button size="sm" variant="outline" onClick={onEdit}><Pencil /> Change</Button>}
          {n.can_edit && <Button size="sm" variant="outline" onClick={() => setRemoving(true)}><Trash2 /> Remove</Button>}
        </div>
      </header>

      {n.earlier_items.length > 0 && (
        <Part title="Still open from the meetings before"><ItemList items={n.earlier_items} about={MeetingLink} /></Part>
      )}

      <Card className="p-5 flex flex-col gap-5">
        {there && <Text title={ahead ? 'Who comes' : 'Who was there'}>{there}</Text>}
        {agenda.length > 0 && <Text title="Agenda"><ol className="list-decimal pl-5 space-y-1">{agenda.map((point, i) => <li key={i}>{point}</li>)}</ol></Text>}
        {n.minutes && <Text title="Notes"><p className="whitespace-pre-line">{n.minutes}</p></Text>}
        {decisions.length > 0 && <Text title="What was decided"><ul className="list-disc pl-5 space-y-1">{decisions.map((point, i) => <li key={i}>{point}</li>)}</ul></Text>}
        {!n.minutes && decisions.length === 0 && (
          <p className="text-sm text-muted-foreground">{ahead ? 'The notes come here after the meeting.' : 'Nobody has written what was said yet.'}</p>
        )}
      </Card>

      {(n.items.length > 0 || n.can_edit) && (
        <Part title="Action items"><ActionItems notes={n} /></Part>
      )}

      <p className="text-sm text-muted-foreground break-words">
        Written by {n.author_name ?? 'the IT department'} on {formatDate(n.created_at, false)}
        {n.edited_at && `, last changed${n.edited_by_name ? ` by ${n.edited_by_name}` : ''} on ${formatDate(n.edited_at, false)}`}. {whoReads(n)}
      </p>

      <DecisionDialog
        config={removing ? {
          title: 'Remove these notes?',
          description: `They are removed for everyone, and can't be brought back.${n.items.length ? ' The action items stay in the tasks of the people who do them.' : ''}`,
          confirmLabel: 'Remove', destructive: true, reason: 'none',
        } : null}
        pending={remove.isPending} onCancel={() => setRemoving(false)} onConfirm={() => remove.mutate()}
      />
    </section>
  );
}

function ActionItems({ notes: n }: { notes: Meeting }) {
  const queryClient = useQueryClient();
  const people = useQuery({
    queryKey: [...STAFF_KEY, 'meeting-people', n.org_id ?? '', n.department_id ?? ''], queryFn: () => staffService.meetingPeople(n), enabled: n.can_edit,
  });
  /** The notes are up to date, and the lists that show them load again. */
  const saved = (result: Meeting) => {
    queryClient.setQueryData([...STAFF_KEY, 'meeting', n.id], result);
    for (const list of ['meetings', 'tasks', 'calendar', 'me']) queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, list] });
  };
  const actions: ItemActions = {
    what: 'action item',
    add: item => staffService.addActionItem(n.id, item).then(saved),
    edit: (id, item) => staffService.editActionItem(n.id, id, item).then(saved),
    remove: id => staffService.removeActionItem(n.id, id).then(saved),
  };
  const there = new Set(n.people.map(p => p.staff_id));
  return (
    <>
      {n.items.length > 0 && <ItemList items={n.items} actions={n.can_edit ? actions : undefined} />}
      {/* Those who were there first */}
      {n.can_edit && <AddItem actions={actions} people={people.data && [...people.data].sort((a, b) => Number(there.has(b.staff_id)) - Number(there.has(a.staff_id)))} />}
    </>
  );
}

const Part = ({ title, children }: { title: string; children: ReactNode }) => (
  <div className="space-y-3"><h3 className="text-lg font-semibold">{title}</h3>{children}</div>
);
const Text = ({ title, children }: { title: string; children: ReactNode }) => (
  <div className="space-y-1.5 min-w-0"><h3 className="font-semibold">{title}</h3><div className="break-words">{children}</div></div>
);
