import { useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, ArrowLeft, ExternalLink, MessageSquarePlus, Pencil, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Project, type ProjectUpdate } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { formatDate } from '../Admin/adminUtils';
import { AddItem, ItemList, type ItemActions } from './ActionItems';
import ProjectBadges from './ProjectBadges';
import ProjectDialog from './ProjectDialog';
import { isOver, leadsOf, projectDeadline } from './projectStates';
import ProjectUpdateForm from './ProjectUpdateForm';
import { dayText, STAFF_KEY } from './staffRoles';

const FIRST = 4;

/** One project: how it is going, who does what, and what was said about it. */
export default function ProjectPage({ id, onBack }: { id: string; onBack: () => void }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [open, setOpen] = useState<'edit' | 'remove' | 'update' | null>(null);
  const key = [...STAFF_KEY, 'project', id];
  const query = useQuery({ queryKey: key, queryFn: () => staffService.project(id), staleTime: 0, retry: false }); // others change it too
  const lists = () => { for (const list of ['projects', 'tasks', 'calendar', 'me']) queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, list] }); };
  const saved = (result: Project) => { queryClient.setQueryData(key, result); lists(); };
  const remove = useMutation({
    mutationFn: () => staffService.removeProject(id),
    onSuccess: () => { toast.success('The project is removed'); onBack(); queryClient.removeQueries({ queryKey: key }); lists(); },
    onError: (err) => { handleError(err, 'The project could not be removed.'); setOpen(null); },
  });
  const back = <Button variant="ghost" size="sm" onClick={onBack} className="-ml-2"><ArrowLeft /> All projects</Button>;

  if (query.isLoading) return <LoadingCards />;
  const p = query.data;
  if (!p) {
    const gone = (query.error as { status?: number } | null)?.status === 404;
    return (
      <div className="space-y-4">
        {back}
        <EmptyState
          icon={<AlertTriangle size={22} />} title={gone ? 'This project is not here' : 'Could not load the project'}
          text={gone ? 'It was removed, or it is not of your body.' : 'Check your connection and try again.'}
        />
      </div>
    );
  }
  const [leads, others, news] = [leadsOf(p), p.people.filter(person => !person.leads), projectDeadline(p)];
  const facts: [string, ReactNode][] = [
    ['What it should achieve', p.details && <span className="whitespace-pre-line">{p.details}</span>],
    ['Led by', leads.map(person => person.full_name).join(', ')],
    ['Others who work on it', others.map(person => person.full_name).join(', ')],
    ['Deadline', p.deadline ? <>{dayText(p.deadline)} {news && <ToneBadge tone={news.tone}>{news.text}</ToneBadge>}</> : 'None yet'],
  ];
  const actions: ItemActions = {
    what: 'task',
    add: item => staffService.addProjectTask(id, item).then(saved),
    edit: (taskId, item) => staffService.editProjectTask(id, taskId, item).then(saved),
    remove: taskId => staffService.removeProjectTask(id, taskId).then(saved),
  };
  const mayGive = p.can_edit && !isOver(p.stage);

  return (
    <section className="space-y-6 max-w-3xl">
      {back}
      <header className="space-y-3">
        <ProjectBadges stage={p.stage} health={p.health} />
        <div className="space-y-1">
          <h2 className="text-xl font-semibold break-words">{p.title}</h2>
          <p className="text-sm text-muted-foreground break-words">{[p.body_name ?? 'All bodies together', p.department_name].filter(Boolean).join(' · ')}</p>
        </div>
        <div className="flex flex-wrap gap-2 empty:hidden">
          {p.link && <Button asChild size="sm" variant="outline"><a href={p.link} target="_blank" rel="noopener noreferrer"><ExternalLink /> Open the link</a></Button>}
          {p.can_edit && !p.is_lead && open !== 'update' && <Button size="sm" variant="outline" onClick={() => setOpen('update')}><MessageSquarePlus /> Write an update</Button>}
          {p.can_edit && <Button size="sm" variant="outline" onClick={() => setOpen('edit')}><Pencil /> Change</Button>}
          {p.can_remove && <Button size="sm" variant="outline" onClick={() => setOpen('remove')}><Trash2 /> Remove</Button>}
        </div>
      </header>

      {leads.length === 0 && !isOver(p.stage) && (
        <Notice>Nobody leads this project any more. {p.can_edit ? 'Choose someone under “Change”.' : 'The admins, editors and leads of the body can choose someone.'}</Notice>
      )}
      {p.waiting && <Notice>{p.passed ? 'The deadline has passed. Say below that it is finished, or choose a new one under “Change”.' : 'Nobody has said for a month how this is going. Write a short update below.'}</Notice>}

      <Card className="p-5">
        <dl className="grid gap-3.5 text-sm">
          {facts.filter(([, value]) => value).map(([label, value]) => (
            <div key={label} className="grid gap-0.5 sm:grid-cols-[11rem_minmax(0,1fr)] sm:gap-3">
              <dt className="text-muted-foreground">{label}</dt>
              <dd className="min-w-0 break-words">{value}</dd>
            </div>
          ))}
        </dl>
      </Card>

      {((p.is_lead && p.can_edit) || open === 'update') && (
        <ProjectUpdateForm key={p.updated_at} project={p} onSaved={result => { saved(result); setOpen(null); }} onCancel={p.is_lead ? undefined : () => setOpen(null)} />
      )}
      <Updates updates={p.updates} />

      {(p.items.length > 0 || mayGive) && (
        <div className="space-y-3">
          <h3 className="text-lg font-semibold">Tasks {p.tasks > 0 && <span className="font-normal text-muted-foreground">({p.tasks_done} of {p.tasks} done)</span>}</h3>
          {p.items.length > 0 && <ItemList items={p.items} actions={p.can_edit ? actions : undefined} />}
          {mayGive && (p.people.length > 0
            ? <AddItem actions={actions} people={p.people} />
            : <p className="text-sm text-muted-foreground">Choose who works on it first. Then you can give them tasks.</p>)}
        </div>
      )}

      <p className="text-sm text-muted-foreground break-words">
        Added by {p.author_name ?? 'the IT department'} on {formatDate(p.created_at, false)}. {p.body_name ? `Everyone who works for ${p.body_name}, HR, management and the IT department see it.` : 'Everyone in the staff area sees it.'}
      </p>

      {open === 'edit' && <ProjectDialog project={p} onSaved={saved} onClose={() => setOpen(null)} />}
      <DecisionDialog
        config={open === 'remove' ? {
          title: 'Remove this project?',
          description: `It is removed for everyone, with all its updates, and can't be brought back.${p.tasks ? ' The tasks stay with the people who do them.' : ''} If it is only over, write an update and choose Finished or Stopped.`,
          confirmLabel: 'Remove', destructive: true, reason: 'none',
        } : null}
        pending={remove.isPending} onCancel={() => setOpen(null)} onConfirm={() => remove.mutate()}
      />
    </section>
  );
}

const Notice = ({ children }: { children: ReactNode }) => (
  <Card className="p-4 flex flex-row items-start gap-3 border-primary-color/40 bg-primary-color/5">
    <AlertTriangle size={18} className="shrink-0 mt-0.5 text-primary-color" aria-hidden /><p className="text-sm min-w-0">{children}</p>
  </Card>
);

function Updates({ updates }: { updates: ProjectUpdate[] }) {
  const [all, setAll] = useState(false);
  return (
    <div className="space-y-3">
      <h3 className="text-lg font-semibold">Updates</h3>
      {updates.length === 0 ? <p className="text-sm text-muted-foreground">Nobody has said how it is going yet.</p> : (
        <Card className="p-0 gap-0 divide-y divide-[hsl(var(--border))]">
          {(all ? updates : updates.slice(0, FIRST)).map(u => (
            <div key={u.id} className="p-4 space-y-1.5">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                <span className="font-medium break-words">{u.author_name ?? 'The IT department'}</span>
                {u.stage && u.health && <ProjectBadges stage={u.stage} health={u.health} />}
                <span className="text-muted-foreground">{formatDate(u.created_at)}</span>
              </div>
              {u.text && <p className="text-sm whitespace-pre-line break-words">{u.text}</p>}
            </div>
          ))}
        </Card>
      )}
      {updates.length > FIRST && <Button variant="ghost" size="sm" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${updates.length}`}</Button>}
    </div>
  );
}
