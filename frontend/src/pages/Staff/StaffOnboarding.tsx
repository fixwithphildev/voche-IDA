import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { AlertTriangle, ArrowLeft, ClipboardCheck, Loader2, Plus } from 'lucide-react';
import { Button } from '../../components/ui/button';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Checklist, type Checklists, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards } from '../Admin/AdminParts';
import { formatDate, useDialogClasses } from '../Admin/adminUtils';
import ChecklistPeople, { waitsForMe } from './ChecklistPeople';
import OnboardingSteps from './OnboardingSteps';
import PersonChecklist from './PersonChecklist';
import PickOne from './PickOne';
import { dayText, STAFF_KEY, today } from './staffRoles';
import ViewSwitch, { type View } from './ViewSwitch';

type ViewId = 'mine' | 'people' | 'steps';

const startOf = (c: Checklist) => c.starts_on;

/** My first weeks, those of the people I lead (everyone for HR and management), and the steps themselves. */
export default function StaffOnboarding({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const [starting, setStarting] = useState(false);
  const list = useQuery({ queryKey: [...STAFF_KEY, 'onboarding'], queryFn: staffService.checklists, staleTime: 0 });
  const go = (to: { show?: ViewId; person?: string }) => {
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
  const views: View<ViewId>[] = [
    ...(mine.length ? [{ id: 'mine' as const, label: 'My checklist', waiting: count(mine) }] : []),
    ...(others.length || me.sees_records ? [{ id: 'people' as const, label: me.sees_records ? 'Everyone' : 'People I lead', waiting: count(others) }] : []),
    ...(me.sees_records || me.superadmin ? [{ id: 'steps' as const, label: 'The steps' }] : []),
  ];
  const view = views.find(v => v.id === params.get('show'))?.id ?? views[0]?.id;

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 empty:hidden">
        <ViewSwitch views={views} view={view} label="Which checklists" onChange={show => setParams({ tab: 'onboarding', show }, { replace: true })} />
        {view === 'people' && me.hr && (
          <Button className="w-full sm:w-auto" onClick={() => setStarting(true)}><Plus /> Start a checklist</Button>
        )}
      </div>

      {!view && <EmptyState icon={<ClipboardCheck size={22} />} title="No checklists now" text="Your checklist is not there any more. Ask HR if you still need it." />}
      {view === 'mine' && mine.map(c => <PersonChecklist key={c.staff_id} checklist={c} canRemove={false} />)}
      {view === 'people' && (
        <ChecklistPeople
          people={others} icon={<ClipboardCheck size={22} />} severalBodies={me.bodies.length > 1} dayOf={startOf}
          empty={{ title: 'No checklists yet', text: 'A checklist starts by itself once HR fills in a start date that is less than 30 days ago, or still to come.' }}
          when={c => `${c.starts_on > today() ? 'Starts on' : 'From'} ${dayText(c.starts_on)}`} finishedText={c => `Finished ${formatDate(c.finished_at, false)}`}
          onOpen={id => go({ show: 'people', person: id })}
        />
      )}
      {view === 'steps' && <OnboardingSteps me={me} />}
      {starting && <StartDialog people={without} onStarted={id => { setStarting(false); go({ show: 'people', person: id }); }} onClose={() => setStarting(false)} />}
    </section>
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
