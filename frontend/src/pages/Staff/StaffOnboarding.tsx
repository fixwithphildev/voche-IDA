import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { AlertTriangle, ArrowLeft, ClipboardCheck, Loader2, Plus, Search } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Checklist, type Checklists, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards, ToneBadge } from '../Admin/AdminParts';
import { formatDate, useDialogClasses } from '../Admin/adminUtils';
import OnboardingSteps from './OnboardingSteps';
import PersonChecklist, { Progress } from './PersonChecklist';
import PickOne from './PickOne';
import { dayText, ONBOARDING_STATES, STAFF_KEY, today } from './staffRoles';

type View = 'mine' | 'people' | 'steps';

const waitsForMe = (c: Checklist) => c.steps.filter(s => s.my_turn).length;

/** My first weeks, those of the people I lead (everyone for HR and management), and the steps themselves. */
export default function StaffOnboarding({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const [starting, setStarting] = useState(false);
  const list = useQuery({ queryKey: [...STAFF_KEY, 'onboarding'], queryFn: staffService.checklists, staleTime: 0 });
  const go = (to: { show?: View; person?: string }) => {
    setParams({ tab: 'onboarding', ...(to.show && { show: to.show }), ...(to.person && { person: to.person }) });
    window.scrollTo({ top: 0 });
  };

  if (list.isLoading) return <LoadingCards />;
  if (!list.data) {
    return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the checklists" text="Check your connection and try again." />;
  }

  const { people, without } = list.data;
  const mine = people.filter(p => p.is_mine);
  const others = people.filter(p => !p.is_mine);
  const person = others.find(p => p.staff_id === params.get('person'));
  if (person) {
    return (
      <div className="space-y-5">
        <Button variant="ghost" size="sm" onClick={() => go({ show: 'people' })}><ArrowLeft /> {me.sees_records ? 'Everyone' : 'People I lead'}</Button>
        <PersonChecklist checklist={person} canRemove={me.hr} onRemoved={() => go({ show: 'people' })} />
      </div>
    );
  }

  const count = (checklists: Checklist[]) => checklists.reduce((sum, c) => sum + waitsForMe(c), 0);
  const views: { id: View; label: string; waiting?: number }[] = [
    ...(mine.length ? [{ id: 'mine' as const, label: 'My checklist', waiting: count(mine) }] : []),
    ...(others.length || me.sees_records ? [{ id: 'people' as const, label: me.sees_records ? 'Everyone' : 'People I lead', waiting: count(others) }] : []),
    ...(me.sees_records || me.superadmin ? [{ id: 'steps' as const, label: 'The steps' }] : []),
  ];
  const view = views.find(v => v.id === params.get('show'))?.id ?? views[0]?.id;

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 empty:hidden">
        {views.length > 1 && (
          <div className="flex flex-wrap gap-1 rounded-xl border border-[hsl(var(--border))] p-1" role="group" aria-label="Which checklists">
            {views.map(v => (
              <button
                key={v.id} type="button" aria-pressed={view === v.id} onClick={() => setParams({ tab: 'onboarding', show: v.id }, { replace: true })}
                className={`rounded-lg px-3 py-1.5 min-h-10 md:min-h-0 text-sm font-medium cursor-pointer transition-colors ${
                  view === v.id ? 'bg-primary-color/10 text-primary-color' : 'text-muted-foreground hover:text-foreground'}`}
              >
                {v.label}{!!v.waiting && <span aria-label={`, ${v.waiting} waiting for you`}> ({v.waiting})</span>}
              </button>
            ))}
          </div>
        )}
        {view === 'people' && me.hr && (
          <Button className="w-full sm:w-auto" onClick={() => setStarting(true)}><Plus /> Start a checklist</Button>
        )}
      </div>

      {!view && <EmptyState icon={<ClipboardCheck size={22} />} title="No checklists now" text="Your checklist is not there any more. Ask HR if you still need it." />}
      {view === 'mine' && mine.map(c => <PersonChecklist key={c.staff_id} checklist={c} canRemove={false} />)}
      {view === 'people' && <PeopleList people={others} severalBodies={me.bodies.length > 1} onOpen={id => go({ show: 'people', person: id })} />}
      {view === 'steps' && <OnboardingSteps me={me} />}
      {starting && <StartDialog people={without} onStarted={id => { setStarting(false); go({ show: 'people', person: id }); }} onClose={() => setStarting(false)} />}
    </section>
  );
}

type Filter = 'unfinished' | 'turn' | 'late' | 'finished' | 'all';

const FILTERS: { id: Filter; label: string; has: (c: Checklist) => boolean }[] = [
  { id: 'unfinished', label: 'Not finished', has: c => c.status !== 'finished' },
  { id: 'turn', label: 'Waiting for me', has: c => waitsForMe(c) > 0 },
  { id: 'late', label: 'Late', has: c => c.status === 'late' },
  { id: 'finished', label: 'Finished', has: c => c.status === 'finished' },
  { id: 'all', label: 'All', has: () => true },
];

function PeopleList({ people, severalBodies, onOpen }: { people: Checklist[]; severalBodies: boolean; onOpen: (id: string) => void }) {
  const classes = useDialogClasses();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<Filter>('unfinished');
  const shown = useMemo(() => {
    const words = search.trim().toLowerCase();
    const rank = (c: Checklist) => (waitsForMe(c) ? 0 : c.status === 'late' ? 1 : 2);
    return people
      .filter(c => FILTERS.find(f => f.id === filter)!.has(c) && (!words || [c.full_name, c.department_name].some(text => text?.toLowerCase().includes(words))))
      .sort((a, b) => rank(a) - rank(b) || a.starts_on.localeCompare(b.starts_on));
  }, [people, search, filter]);

  if (people.length === 0) {
    return (
      <EmptyState
        icon={<ClipboardCheck size={22} />} title="No checklists yet"
        text="A checklist starts by itself once HR fills in a start date that is less than 30 days ago, or still to come."
      />
    );
  }
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <div className="relative w-full sm:w-64">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Name or department" aria-label="Search the checklists" className="pl-8" />
        </div>
        <Select value={filter} onValueChange={v => setFilter(v as Filter)}>
          <SelectTrigger className="w-full sm:w-56" aria-label="Which ones"><SelectValue /></SelectTrigger>
          <SelectContent className={classes.menu}>
            {FILTERS.map(f => (
              <SelectItem key={f.id} value={f.id} className={`cursor-pointer ${classes.option}`}>{f.label} ({people.filter(f.has).length})</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      {shown.length === 0 ? (
        <EmptyState icon={<ClipboardCheck size={22} />} title="Nobody here" text={filter === 'unfinished' && !search ? 'Everyone has finished.' : 'Try another choice.'} />
      ) : (
        <Card className="divide-y divide-[hsl(var(--border))]">
          {shown.map(c => {
            const state = ONBOARDING_STATES[c.status];
            const next = c.steps.find(s => !s.done_at);
            const waiting = waitsForMe(c);
            return (
              <div key={c.staff_id} className="p-4 flex flex-wrap items-center gap-x-4 gap-y-3">
                <div className="flex-1 min-w-[200px]">
                  <p className="font-medium break-words">{c.full_name}</p>
                  <p className="text-sm text-muted-foreground break-words">
                    {[c.job_title, c.department_name ?? 'No department', severalBodies && (c.body_name ?? 'All bodies')].filter(Boolean).join(' · ')}
                  </p>
                  <p className="text-sm text-muted-foreground">{c.starts_on > today() ? 'Starts on' : 'From'} {dayText(c.starts_on)}</p>
                </div>
                <div className="w-full sm:w-80 space-y-1.5">
                  <div className="flex flex-wrap gap-1.5">
                    <ToneBadge tone={state.tone}>{state.label}</ToneBadge>
                    {waiting > 0 && <ToneBadge tone="amber">{waiting === 1 ? '1 step for you' : `${waiting} steps for you`}</ToneBadge>}
                  </div>
                  <Progress checklist={c} />
                  <p className="text-sm text-muted-foreground break-words">{next ? `Next: ${next.title}` : `Finished ${formatDate(c.finished_at, false)}`}</p>
                </div>
                <Button variant={waiting ? 'default' : 'outline'} size="sm" onClick={() => onOpen(c.staff_id)} aria-label={`Open the checklist of ${c.full_name}`}>Open</Button>
              </div>
            );
          })}
        </Card>
      )}
    </div>
  );
}

function StartDialog({ people, onStarted, onClose }: { people: Checklists['without']; onStarted: (staffId: string) => void; onClose: () => void }) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [staffId, setStaffId] = useState('');
  const start = useMutation({
    mutationFn: () => staffService.startChecklist(staffId),
    onSuccess: async started => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(`${started.full_name} has a checklist`);
      onStarted(started.staff_id);
    },
    onError: (err) => handleError(err, 'The checklist could not be started.'),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (staffId && !start.isPending) start.mutate(); };
  return (
    <Dialog open onOpenChange={open => { if (!open && !start.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[480px] border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>Start a checklist</DialogTitle>
            <DialogDescription className={classes.muted}>
              This happens by itself for people who start soon or started in the last 30 days. For someone who has been here longer, the days count from today.
            </DialogDescription>
          </DialogHeader>
          <PickOne
            id="checklist-person" label="For" none="Choose a person" value={staffId} onChange={setStaffId}
            options={people.map(p => ({ id: p.staff_id, name: `${p.full_name} · ${p.body_name ?? 'All bodies'}` }))}
            hint={people.length ? undefined : 'Everyone on the staff list has one already.'}
          />
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={start.isPending}>Cancel</Button>
            <Button type="submit" disabled={!staffId || start.isPending}>{start.isPending && <Loader2 className="animate-spin" />} Start</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
