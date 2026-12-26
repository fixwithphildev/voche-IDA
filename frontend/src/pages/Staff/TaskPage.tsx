import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Link } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, Check, FolderKanban, Loader2, NotebookPen, Pencil, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type StaffTaskWithNotes } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards, ToneBadge, type DecisionConfig } from '../Admin/AdminParts';
import { formatDate } from '../Admin/adminUtils';
import ProgressFields, { needsReason, progressOf } from './ProgressFields';
import { problemOf } from './SignBox';
import { dayText, isConfirmed, STAFF_KEY, taskFrom, TASK_STATES, taskState } from './staffRoles';
import TaskDialog from './TaskDialog';

const NOT_YET: DecisionConfig = {
  title: 'Not done yet?',
  description: 'The task goes back to "In progress" with your comment.',
  confirmLabel: 'Send back',
  reason: 'required',
  reasonLabel: 'What is still missing',
  reasonHint: 'The second page needs a source',
};
const removeConfig = (task: StaffTaskWithNotes): DecisionConfig => ({
  title: 'Remove this task?',
  description: task.kind === 'deliverable'
    ? 'It is removed with all its comments, and can\'t be brought back. It stays in the signed agreement.'
    : task.meeting_id || task.project_id
      ? `It is removed with all its comments, also from the ${task.meeting_id ? 'notes of the meeting' : 'project'}, and can't be brought back.`
    : 'It is removed with all its comments, and can\'t be brought back.',
  confirmLabel: 'Remove', destructive: true, reason: 'none',
});

/** One task: the person says how it is going, their lead or HR confirms it, and everyone who sees it can comment. */
export default function TaskPage({ id, onBack }: { id: string; onBack: () => void }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [open, setOpen] = useState<'edit' | 'remove' | 'not_yet' | null>(null);
  const key = [...STAFF_KEY, 'task', id];
  const task = useQuery({ queryKey: key, queryFn: () => staffService.task(id), retry: false, staleTime: 0 }); // others change it too
  const changed = (result: StaffTaskWithNotes) => {
    queryClient.setQueryData(key, result);
    queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'tasks'] });
    queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'me'] }); // how many wait for me
  };
  const decide = useMutation({
    mutationFn: ({ confirm, text }: { confirm: boolean; text?: string }) => staffService.decideTask(id, confirm, text),
    onSuccess: result => { toast.success(result.status === 'confirmed' ? 'Confirmed' : `Sent back to ${result.full_name}`); changed(result); },
    onError: (err) => { handleError(err, 'This could not be saved.'); task.refetch(); },
    onSettled: () => setOpen(null),
  });
  const remove = useMutation({
    mutationFn: () => staffService.removeTask(id),
    onSuccess: () => {
      toast.success('The task is removed');
      onBack();
      queryClient.removeQueries({ queryKey: key });
      queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'tasks'] });
      queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'me'] });
    },
    onError: (err) => { handleError(err, 'The task could not be removed.'); setOpen(null); },
  });
  const back = <Button variant="ghost" size="sm" onClick={onBack} className="-ml-2"><ArrowLeft /> All tasks</Button>;

  if (task.isLoading) return <LoadingCards />;
  const t = task.data;
  if (!t) {
    return (
      <div className="space-y-4">
        {back}
        <EmptyState icon={<AlertTriangle size={22} />} title="This task can't be opened" text={problemOf(task.error)[0]} />
      </div>
    );
  }
  const state = taskState(t);
  const facts: [string, string | null | undefined][] = [
    ['Whose task', t.is_mine ? 'Yours' : [t.full_name, t.department_name, t.body_name].filter(Boolean).join(' · ')],
    ['Where from', `${taskFrom(t)}${t.meeting_on ? ` on ${dayText(t.meeting_on)}` : ''}`],
    ['Due date', dayText(t.due_date)],
    ['Confirmed', t.confirmed_at && `${formatDate(t.confirmed_at, false)}${t.confirmed_by_name ? ` by ${t.confirmed_by_name}` : ''}`],
    ['Who sees it', `${t.is_mine ? 'You, your' : 'The person, their'} lead, HR and management${t.shared ? `, and ${t.is_mine ? 'your' : 'their'} team` : ''}${t.project_id ? ', and those who work on the project' : ''}${t.meeting_id || t.project_id ? `. In the ${t.meeting_id ? 'meeting notes' : 'project'}, others see only what it is and how far` : ''}`],
  ];

  return (
    <section className="space-y-6 max-w-3xl">
      {back}
      <header className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <ToneBadge tone={state.tone}>{state.label}</ToneBadge>
          {t.overdue && <ToneBadge tone="red">Late</ToneBadge>}
        </div>
        <h2 className="text-xl font-semibold break-words">{t.title}</h2>
        {t.details && (
          <p className="whitespace-pre-line break-words">
            {t.kind === 'deliverable' && <span className="text-muted-foreground">Done when: </span>}{t.details}
          </p>
        )}
      </header>

      <Card className="p-5 flex flex-col gap-4">
        <dl className="grid gap-2.5 text-sm">
          {facts.filter(([, value]) => value).map(([label, value]) => (
            <div key={label} className="flex gap-3">
              <dt className="text-muted-foreground w-24 shrink-0">{label}</dt>
              <dd className="min-w-0 break-words">{value}</dd>
            </div>
          ))}
        </dl>
        <div className="flex flex-wrap gap-2 empty:hidden">
          {t.meeting_id && <Button asChild variant="outline" size="sm"><Link to={`/staff?tab=meetings&meeting=${t.meeting_id}`}><NotebookPen /> Open the meeting notes</Link></Button>}
          {t.project_id && <Button asChild variant="outline" size="sm"><Link to={`/staff?tab=projects&project=${t.project_id}`}><FolderKanban /> Open the project</Link></Button>}
          {t.can_edit && (
            <>
              <Button variant="outline" size="sm" onClick={() => setOpen('edit')}><Pencil /> {t.kind === 'deliverable' ? 'Change the due date' : 'Edit'}</Button>
              <Button variant="outline" size="sm" onClick={() => setOpen('remove')}><Trash2 /> Remove</Button>
            </>
          )}
        </div>
      </Card>

      {t.can_confirm && (
        <Card className="p-5 border-primary-color/40 flex flex-col gap-4">
          <div className="space-y-1">
            <h3 className="font-semibold">Is it done?</h3>
            <p className="text-sm text-muted-foreground">
              {t.full_name} says it was finished on {formatDate(t.done_at, false)}.
              {!t.is_lead && t.lead_name && ` ${t.lead_name}, their lead, can confirm it too.`}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => decide.mutate({ confirm: true })} disabled={decide.isPending}>
              {decide.isPending && open === null ? <Loader2 className="animate-spin" /> : <Check />} Yes, confirm
            </Button>
            <Button variant="outline" onClick={() => setOpen('not_yet')} disabled={decide.isPending}>Not yet</Button>
          </div>
        </Card>
      )}
      {t.can_update && <Progress key={t.notes.length} task={t} onChange={changed} />}

      <section className="space-y-3">
        <h3 className="font-semibold">What happened</h3>
        {t.notes.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nothing yet.</p>
        ) : (
          <Card className="divide-y divide-[hsl(var(--border))]">
            {t.notes.map(n => (
              <div key={n.id} className="p-4 space-y-1.5">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                  <span className="font-medium break-words">{n.author_name ?? 'Someone who left'}</span>
                  {n.status && <ToneBadge tone={TASK_STATES[n.status].tone}>{TASK_STATES[n.status].label}</ToneBadge>}
                  <span className="text-muted-foreground">{formatDate(n.created_at)}</span>
                </div>
                {n.text && <p className="text-sm whitespace-pre-line break-words">{n.text}</p>}
              </div>
            ))}
          </Card>
        )}
        {!t.can_update && <Comment key={t.notes.length} task={t} onChange={changed} />}
        {t.can_reopen && (
          <Button variant="outline" size="sm" onClick={() => setOpen('not_yet')} disabled={decide.isPending}>It isn't done after all</Button>
        )}
      </section>

      {open === 'edit' && <TaskDialog task={t} onSaved={changed} onClose={() => setOpen(null)} />}
      <DecisionDialog
        config={open === 'not_yet' ? NOT_YET : null} pending={decide.isPending}
        onCancel={() => setOpen(null)} onConfirm={({ reason }) => decide.mutate({ confirm: false, text: reason })}
      />
      <DecisionDialog
        config={open === 'remove' ? removeConfig(t) : null} pending={remove.isPending}
        onCancel={() => setOpen(null)} onConfirm={() => remove.mutate()}
      />
    </section>
  );
}

function Progress({ task, onChange }: { task: StaffTaskWithNotes; onChange: (task: StaffTaskWithNotes) => void }) {
  const { handleError } = useErrorHandler();
  const [value, setValue] = useState(() => progressOf(task));
  const save = useMutation({
    mutationFn: () => staffService.updateTask(task.id, value),
    onSuccess: result => { toast.success('Saved'); onChange(result); },
    onError: (err) => handleError(err, 'This could not be saved.'),
  });
  const ready = !needsReason(task, value) && (value.status !== task.status || !!value.text.trim());
  const submit = (e: FormEvent) => { e.preventDefault(); if (ready && !save.isPending) save.mutate(); };
  return (
    <Card className="p-5">
      <form onSubmit={submit} className="space-y-4">
        <h3 className="font-semibold">How is it going?</h3>
        <ProgressFields task={task} value={value} onChange={setValue} />
        <p className="text-sm text-muted-foreground">
          {isConfirmed(task) && `When you say it is done, ${task.lead_name ?? 'HR'} confirms it. `}
          {task.shared ? 'Your lead, HR, management and your team can read your notes.' : 'Your lead, HR and management can read your notes.'}
          {task.meeting_id && ' Everyone who reads the meeting notes sees how far it is, but not what you write here.'}
          {task.project_id && ' So can those who work on the project. The others who see the project only see how far it is.'}
        </p>
        <Button type="submit" disabled={!ready || save.isPending}>{save.isPending && <Loader2 className="animate-spin" />} Save</Button>
      </form>
    </Card>
  );
}

function Comment({ task, onChange }: { task: StaffTaskWithNotes; onChange: (task: StaffTaskWithNotes) => void }) {
  const { handleError } = useErrorHandler();
  const [text, setText] = useState('');
  const send = useMutation({
    mutationFn: () => staffService.commentOnTask(task.id, text),
    onSuccess: onChange,
    onError: (err) => handleError(err, 'Your comment could not be sent.'),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (text.trim() && !send.isPending) send.mutate(); };
  return (
    <form onSubmit={submit} className="space-y-2">
      <Label htmlFor="task-comment">Your comment</Label>
      <Textarea id="task-comment" value={text} onChange={e => setText(e.target.value)} maxLength={1000} rows={2} aria-describedby="task-comment-hint" />
      <p id="task-comment-hint" className="text-sm text-muted-foreground">Everyone who sees this task can read it.</p>
      <Button type="submit" size="sm" disabled={!text.trim() || send.isPending}>{send.isPending && <Loader2 className="animate-spin" />} Send</Button>
    </form>
  );
}
