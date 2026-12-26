import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { AlertTriangle, CalendarCheck, ListChecks, Lock, MessageSquare, Plus, Search } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type CheckinEvery, type StaffBody, type StaffMe, type StaffTask, type TaskPerson } from '../../services/staffService';
import { EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { formatDate, useDialogClasses } from '../Admin/adminUtils';
import CheckIn from './CheckIn';
import { CHECKIN_EVERY, dayText, isFinished, shortName, STAFF_KEY, taskFrom, taskState, waitsToBeConfirmed } from './staffRoles';
import TaskDialog from './TaskDialog';
import TaskPage from './TaskPage';

type View = 'mine' | 'led' | 'team' | 'checkins';

const isOpen = (t: StaffTask) => !isFinished(t) && !waitsToBeConfirmed(t);

/** What I have to do, what the people I lead have to do (everyone for HR and management), and what my team shares. */
export default function StaffTasks({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const queryClient = useQueryClient();
  const [adding, setAdding] = useState(false);
  const list = useQuery({ queryKey: [...STAFF_KEY, 'tasks'], queryFn: staffService.tasks, staleTime: 0, enabled: me.staff_login });
  const taskId = params.get('task');
  const personId = params.get('person'); // from the dashboard: only this person's
  const go = (to: { show?: string | null; person?: string | null; task?: string; checkin?: string }) => {
    setParams({ tab: 'tasks', ...(to.show && { show: to.show }), ...(to.person && { person: to.person }), ...(to.task && { task: to.task }), ...(to.checkin && { checkin: to.checkin }) });
    window.scrollTo({ top: 0 });
  };

  if (!me.staff_login) {
    return (
      <EmptyState
        icon={<Lock size={22} />}
        title="Tasks belong to staff logins"
        text="You need your own staff login here. You are signed in with your VOCHE account now."
      />
    );
  }
  if (taskId) return <TaskPage key={taskId} id={taskId} onBack={() => go({ show: params.get('show'), person: personId })} />;
  if (list.isLoading) return <LoadingCards />;
  if (!list.data) {
    return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the tasks" text="Check your connection and try again." />;
  }

  const { tasks, people } = list.data;
  const mine = tasks.filter(t => t.is_mine);
  const led = tasks.filter(t => !t.is_mine && (t.is_lead || me.sees_records));
  const team = tasks.filter(t => !t.is_mine && !t.is_lead && !me.sees_records);
  const myPlaces = people.filter(p => p.is_mine);
  const others = people.filter(p => !p.is_mine);
  const mayAssign = others.filter(p => p.is_lead || me.hr);
  const person = others.find(p => p.staff_id === personId);
  const late = others.filter(p => p.checkin_due).length;
  const views: { id: View; label: string; waiting?: number }[] = [
    { id: 'mine', label: 'My tasks', waiting: mine.filter(t => t.overdue).length + Number(myPlaces.some(p => p.checkin_due)) },
    ...(others.length ? [{ id: 'led' as const, label: me.sees_records ? 'Everyone' : 'People I lead', waiting: led.filter(t => t.my_turn).length }] : []),
    ...(others.length || me.sees_all_bodies ? [{ id: 'checkins' as const, label: 'Check-ins' }] : []),
    ...(me.sees_records ? [] : [{ id: 'team' as const, label: 'My team' }]),
  ];
  const view = views.find(v => v.id === params.get('show'))?.id ?? 'mine';
  const open = (id: string) => go({ show: view, person: person?.staff_id, task: id });

  if (params.get('checkin') && mine.some(isOpen)) {
    return (
      <CheckIn
        key={params.get('checkin')} tasks={mine.filter(isOpen)} onDone={() => go({})}
        onReload={async () => { await queryClient.refetchQueries({ queryKey: [...STAFF_KEY, 'tasks'] }); go({ checkin: String(Date.now()) }); }}
      />
    );
  }
  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1 rounded-xl border border-[hsl(var(--border))] p-1" role="group" aria-label="Which tasks">
          {views.map(v => (
            <button
              key={v.id} type="button" aria-pressed={view === v.id} onClick={() => setParams({ tab: 'tasks', ...(v.id !== 'mine' && { show: v.id }) }, { replace: true })}
              className={`rounded-lg px-3 py-1.5 min-h-10 md:min-h-0 text-sm font-medium cursor-pointer transition-colors ${
                view === v.id ? 'bg-primary-color/10 text-primary-color' : 'text-muted-foreground hover:text-foreground'}`}
            >
              {v.label}{!!v.waiting && <span aria-label={`, ${v.waiting} waiting for you`}> ({v.waiting})</span>}
            </button>
          ))}
        </div>
        <Button className="w-full sm:w-auto" onClick={() => setAdding(true)}><Plus /> Add a task</Button>
      </div>

      {view === 'mine' && (
        <>
          {mine.some(isOpen) && <CheckInCard places={myPlaces} open={mine.filter(isOpen).length} onStart={() => go({ checkin: '1' })} />}
          <TaskList tasks={mine} onOpen={open} empty="The deliverables of your agreement come here once HR has approved it. You can add your own tasks too." />
        </>
      )}
      {view === 'led' && (
        <>
          {person && (
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="font-semibold break-words">Tasks of {person.full_name}</h2>
              <Button variant="outline" size="sm" onClick={() => go({ show: 'led' })}>Show {me.sees_records ? 'everyone' : 'all'}</Button>
            </div>
          )}
          <TaskList
            key={person?.staff_id} tasks={person ? led.filter(t => t.staff_id === person.staff_id) : led} onOpen={open} withPeople
            severalBodies={me.bodies.length > 1} manages={mayAssign.length > 0}
            empty={mayAssign.length ? 'Give someone a task, or wait until their agreement is approved.' : 'Deliverables come here once an agreement is approved.'}
          />
        </>
      )}
      {view === 'team' && (
        <>
          <p className="text-sm text-muted-foreground max-w-2xl">
            What the people in your department, and those with the same lead, are working on. You can read these tasks and leave a comment.
          </p>
          <TaskList tasks={team} onOpen={open} withPeople empty="Your colleagues' deliverables come here once their agreements are approved." />
        </>
      )}
      {view === 'checkins' && (
        <>
          {me.can_set_checkins && <Rhythm bodies={me.bodies} />}
          {others.length > 0 && <CheckIns people={others} late={late} severalBodies={me.bodies.length > 1} />}
        </>
      )}
      {adding && (
        <TaskDialog
          people={[...myPlaces, ...mayAssign]}
          startWith={view !== 'led' || !mayAssign.length ? myPlaces[0]?.staff_id : person && mayAssign.includes(person) ? person.staff_id : mayAssign.length > 1 ? '' : mayAssign[0].staff_id}
          onClose={() => setAdding(false)}
        />
      )}
    </section>
  );
}

function CheckInCard({ places, open, onStart }: { places: TaskPerson[]; open: number; onStart: () => void }) {
  const due = places.some(p => p.checkin_due);
  const next = places.map(p => p.next_checkin_on).filter(Boolean).sort()[0];
  return (
    <Card className={`p-5 flex flex-wrap items-center gap-4 ${due ? 'border-primary-color/40 bg-primary-color/5' : ''}`}>
      <CalendarCheck size={22} className="text-primary-color shrink-0" aria-hidden />
      <div className="flex-1 min-w-[200px]">
        <p className="font-semibold">{due ? 'It is time for your check-in' : `Your next check-in is on ${dayText(next)}`}</p>
        <p className="text-sm text-muted-foreground">
          Say how your {open === 1 ? 'open task is' : `${open} open tasks are`} going. {places.length === 1 && `${CHECKIN_EVERY[places[0].checkin_every]}.`}
        </p>
      </div>
      <Button variant={due ? 'default' : 'outline'} onClick={onStart} className="w-full sm:w-auto">{due ? 'Check in' : 'Check in now'}</Button>
    </Card>
  );
}

type Filter = 'unfinished' | 'turn' | 'late' | 'blocked' | 'done' | 'finished' | 'all';

const FILTERS: { id: Filter; label: string; has: (t: StaffTask) => boolean }[] = [
  { id: 'unfinished', label: 'Not finished', has: t => !isFinished(t) },
  { id: 'turn', label: 'For me to confirm', has: t => t.my_turn },
  { id: 'late', label: 'Late', has: t => t.overdue },
  { id: 'blocked', label: 'Blocked', has: t => t.status === 'blocked' },
  { id: 'done', label: 'Done, not confirmed yet', has: waitsToBeConfirmed },
  { id: 'finished', label: 'Finished', has: isFinished },
  { id: 'all', label: 'All', has: () => true },
];

function TaskList({ tasks, onOpen, empty, withPeople, severalBodies, manages }: {
  tasks: StaffTask[]; onOpen: (id: string) => void; empty: string; withPeople?: boolean; severalBodies?: boolean; manages?: boolean;
}) {
  const classes = useDialogClasses();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<Filter>('unfinished');
  const shown = useMemo(() => {
    const words = search.trim().toLowerCase();
    return tasks
      .filter(t => FILTERS.find(f => f.id === filter)!.has(t)
        && (!words || [t.title, t.full_name, t.department_name].some(text => text?.toLowerCase().includes(words))))
      .sort((a, b) => Number(b.my_turn) - Number(a.my_turn));
  }, [tasks, search, filter]);

  if (tasks.length === 0) return <EmptyState icon={<ListChecks size={22} />} title="No tasks yet" text={empty} />;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        {withPeople && (
          <div className="relative w-full sm:w-64">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
            <Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Name, department or task" aria-label="Search the tasks" className="pl-8" />
          </div>
        )}
        <Select value={filter} onValueChange={v => setFilter(v as Filter)}>
          <SelectTrigger className="w-full sm:w-64" aria-label="Which ones"><SelectValue /></SelectTrigger>
          <SelectContent className={classes.menu}>
            {FILTERS.filter(f => f.id !== 'turn' || manages).map(f => (
              <SelectItem key={f.id} value={f.id} className={`cursor-pointer ${classes.option}`}>{f.label} ({tasks.filter(f.has).length})</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {shown.length === 0 ? (
        <EmptyState icon={<ListChecks size={22} />} title="Nothing here" text={filter === 'unfinished' && !search ? 'Everything is finished.' : 'Try another choice.'} />
      ) : (
        <Card className="divide-y divide-[hsl(var(--border))]">
          {shown.map(t => {
            const state = taskState(t);
            return (
              <div key={t.id} className="p-4 flex flex-wrap items-center gap-x-4 gap-y-2">
                <div className="flex-1 min-w-[220px]">
                  <p className="font-medium break-words">{t.title}</p>
                  <p className="text-sm text-muted-foreground break-words">
                    {[withPeople && t.full_name, withPeople && (t.department_name ?? (severalBodies ? 'No department' : null)), severalBodies && (t.body_name ?? 'All bodies'), taskFrom(t)]
                      .filter(Boolean).join(' · ')}
                  </p>
                </div>
                <div className="w-full sm:w-60 space-y-1">
                  <div className="flex flex-wrap gap-1.5">
                    <ToneBadge tone={state.tone}>{state.label}</ToneBadge>
                    {t.overdue && <ToneBadge tone="red">Late</ToneBadge>}
                  </div>
                  <p className="text-sm text-muted-foreground flex flex-wrap items-center gap-x-3">
                    {isFinished(t) ? `Finished ${formatDate(t.confirmed_at ?? t.done_at, false)}` : `Due ${dayText(t.due_date)}`}
                    {t.comments > 0 && (
                      <span className="inline-flex items-center gap-1">
                        <MessageSquare size={13} aria-hidden /> {t.comments}<span className="sr-only"> {t.comments === 1 ? 'note' : 'notes'}</span>
                      </span>
                    )}
                  </p>
                </div>
                <div className="sm:w-28 sm:text-right">
                  <Button variant={t.my_turn ? 'default' : 'outline'} size="sm" onClick={() => onOpen(t.id)} aria-label={`${t.my_turn ? 'Confirm' : t.can_update ? 'Update' : 'Open'}: ${t.title}`}>
                    {t.my_turn ? 'Confirm' : t.can_update && !isFinished(t) ? 'Update' : 'Open'}
                  </Button>
                </div>
              </div>
            );
          })}
        </Card>
      )}
    </div>
  );
}

function CheckIns({ people, late, severalBodies }: { people: TaskPerson[]; late: number; severalBodies: boolean }) {
  // Those who should have checked in first, then who has open tasks, then the others
  const rank = (p: TaskPerson) => (p.checkin_due ? 0 : p.next_checkin_on ? 1 : 2);
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground max-w-2xl">
        {late === 0 ? 'Everyone with open tasks is up to date.' : late === 1 ? '1 person has not checked in yet.' : `${late} people have not checked in yet.`}
        {late > 0 && ' VOCHE doesn\'t send emails yet, so remind them yourself.'}
      </p>
      <Card className="divide-y divide-[hsl(var(--border))]">
        {[...people].sort((a, b) => rank(a) - rank(b)).map(p => (
          <div key={p.staff_id} className="p-4 flex flex-wrap items-center gap-x-4 gap-y-2">
            <div className="flex-1 min-w-[200px]">
              <p className="font-medium break-words">{p.full_name}</p>
              <p className="text-sm text-muted-foreground break-words">
                {[p.job_title, p.department_name ?? 'No department', severalBodies && (p.body_name ?? 'All bodies')].filter(Boolean).join(' · ')}
              </p>
            </div>
            <div className="w-full sm:w-80 space-y-1">
              {p.checkin_due ? <ToneBadge tone="amber">Not checked in yet</ToneBadge>
                : p.next_checkin_on ? <ToneBadge tone="green">Up to date</ToneBadge> : <ToneBadge tone="gray">No open tasks</ToneBadge>}
              <p className="text-sm text-muted-foreground">
                {p.last_checkin_at ? `Last check-in ${formatDate(p.last_checkin_at, false)}` : 'No check-in so far'}
                {p.next_checkin_on && ` · ${p.checkin_due ? 'was due' : 'next'} ${dayText(p.next_checkin_on)}`}
              </p>
            </div>
          </div>
        ))}
      </Card>
    </div>
  );
}

/** How often each body's people are asked to check in. HR and superadmins. */
function Rhythm({ bodies }: { bodies: StaffBody[] }) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const save = useMutation({
    mutationFn: ({ body, every }: { body: StaffBody; every: CheckinEvery }) => staffService.setCheckins(body.org_id, every),
    onSuccess: async (_, { body }) => { await queryClient.invalidateQueries({ queryKey: STAFF_KEY }); toast.success(`${shortName(body)} is up to date`); },
    onError: (err) => handleError(err, 'This could not be saved.'),
  });
  return (
    <Card className="p-5 flex flex-col gap-4">
      <div>
        <h2 className="font-semibold">How often people check in</h2>
        <p className="text-sm text-muted-foreground">Everyone with open tasks is asked how they are going.</p>
      </div>
      <ul className="grid gap-x-10 gap-y-3 md:grid-cols-2">
        {bodies.map(b => (
          <li key={b.org_id} className="flex flex-wrap items-center justify-between gap-2">
            <span id={`rhythm-${b.org_id}`} className="text-sm min-w-0 break-words">{shortName(b)}</span>
            <Select
              value={save.isPending && save.variables.body.org_id === b.org_id ? save.variables.every : b.checkin_every}
              onValueChange={v => save.mutate({ body: b, every: v as CheckinEvery })} disabled={save.isPending}
            >
              <SelectTrigger className="w-full sm:w-60" aria-labelledby={`rhythm-${b.org_id}`}><SelectValue /></SelectTrigger>
              <SelectContent className={classes.menu}>
                {(Object.keys(CHECKIN_EVERY) as CheckinEvery[]).map(every => (
                  <SelectItem key={every} value={every} className={`cursor-pointer ${classes.option}`}>{CHECKIN_EVERY[every]}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </li>
        ))}
      </ul>
    </Card>
  );
}
