import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { toast } from 'sonner';
import { PartyPopper, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Checklist, type Checklists, type ChecklistStep } from '../../services/staffService';
import { DecisionDialog, ToneBadge } from '../Admin/AdminParts';
import { formatDate } from '../Admin/adminUtils';
import ChecklistSteps, { Progress } from './ChecklistSteps';
import { dayText, ONBOARDING_STATES, STAFF_KEY, today } from './staffRoles';

/** Whose move it is, for a step that is still open. */
function whoTicks(step: ChecklistStep, c: Checklist): string | null {
  switch (step.ticked_by) {
    case 'person': return c.is_mine ? null : `${c.full_name} ticks this`;
    case 'lead': return c.is_lead ? 'You tick this, as the lead' : `${c.lead_name ?? 'HR'} ticks this`;
    case 'hr': return 'HR ticks this';
    default: return 'VOCHE ticks this by itself';
  }
}

/** Where someone does the steps that VOCHE ticks. */
const PLACES: Partial<Record<ChecklistStep['ticked_by'], { to: string; label: string }>> = {
  details: { to: '/staff?tab=directory', label: 'Open the staff directory' },
  agreement: { to: '/staff?tab=agreements', label: 'Open your agreement' },
};

/** Someone's first weeks, step by step. */
export default function PersonChecklist({ checklist: c, canRemove, onRemoved }: { checklist: Checklist; canRemove: boolean; onRemoved?: () => void }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [removing, setRemoving] = useState(false);
  const tick = useMutation({
    mutationFn: (step: ChecklistStep) => staffService.tickStep(c.staff_id, step.id, !step.done_at),
    onSuccess: saved => {
      queryClient.setQueryData<Checklists>([...STAFF_KEY, 'onboarding'], old => old && { ...old, people: old.people.map(p => p.staff_id === saved.staff_id ? saved : p) });
      if (saved.status === 'finished') toast.success(c.is_mine ? 'That was the last step. Well done!' : `${c.full_name} has finished every step`);
    },
    onError: (err) => handleError(err, 'This step could not be saved.'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: STAFF_KEY }),
  });
  const remove = useMutation({
    mutationFn: () => staffService.removeChecklist(c.staff_id),
    onSuccess: async () => {
      onRemoved?.();
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(`The checklist of ${c.full_name} is removed`);
    },
    onError: (err) => handleError(err, 'The checklist could not be removed.'),
    onSettled: () => setRemoving(false),
  });
  const state = ONBOARDING_STATES[c.status];

  return (
    <div className="space-y-4">
      <Card className="p-5 flex flex-col gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-lg font-semibold break-words">
              {c.is_mine ? (c.status === 'finished' ? 'You have finished your first steps' : 'Welcome! These are your first steps') : c.full_name}
            </h2>
            <p className="text-sm text-muted-foreground break-words">
              {[c.job_title, c.department_name, c.body_name ?? 'All bodies', c.lead_name && `Lead: ${c.lead_name}`].filter(Boolean).join(' · ')}
            </p>
            <p className="text-sm text-muted-foreground">
              {c.finished_at ? `Finished on ${formatDate(c.finished_at, false)}` : `${c.starts_on > today() ? 'Starts on' : 'The days count from'} ${dayText(c.starts_on)}`}
            </p>
          </div>
          <ToneBadge tone={state.tone}>{state.label}</ToneBadge>
        </div>
        <Progress steps={c.steps} />
      </Card>

      <ChecklistSteps
        steps={c.steps} idOf={step => step.id} saving={tick.isPending ? tick.variables.id : undefined} onTick={step => tick.mutate(step)}
        whoTicks={step => whoTicks(step, c)} doneText={step => `, ticked by ${step.done_by_name ?? 'VOCHE'}`}
        place={step => {
          const place = c.is_mine && PLACES[step.ticked_by];
          return place && <Link to={place.to} className="block text-sm text-primary hover:underline">{place.label}</Link>;
        }}
      />

      {c.is_mine && c.status === 'finished' && (
        <p className="text-sm text-muted-foreground flex items-center gap-2"><PartyPopper size={16} aria-hidden /> Thank you. HR and your lead can see that you are done.</p>
      )}
      {canRemove && (
        <Button variant="outline" size="sm" onClick={() => setRemoving(true)}><Trash2 /> Remove this checklist</Button>
      )}
      <DecisionDialog
        config={removing ? {
          title: `Remove the checklist of ${c.full_name}?`,
          description: "It won't start by itself again. You can start it again later, and what is ticked now still counts then.",
          confirmLabel: 'Remove', destructive: true, reason: 'none',
        } : null}
        pending={remove.isPending} onCancel={() => setRemoving(false)} onConfirm={() => remove.mutate()}
      />
    </div>
  );
}
