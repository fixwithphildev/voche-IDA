import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { toast } from 'sonner';
import { Check, ExternalLink, Loader2, PartyPopper, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Checklist, type Checklists, type ChecklistStep } from '../../services/staffService';
import { DecisionDialog, ToneBadge } from '../Admin/AdminParts';
import { formatDate } from '../Admin/adminUtils';
import { dayText, ONBOARDING_STATES, STAFF_KEY, today } from './staffRoles';

/** How many steps are done, as a bar and in words. */
export function Progress({ checklist: c }: { checklist: Checklist }) {
  const done = c.steps.filter(s => s.done_at).length;
  return (
    <div className="flex items-center gap-3">
      <div className="h-2 flex-1 rounded-full bg-muted overflow-hidden" aria-hidden>
        <div className="h-full rounded-full bg-primary-color transition-[width]" style={{ width: `${(done / Math.max(1, c.steps.length)) * 100}%` }} />
      </div>
      <p className="text-sm whitespace-nowrap">{done} of {c.steps.length} done</p>
    </div>
  );
}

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
        <Progress checklist={c} />
      </Card>

      <Card>
        <ul className="divide-y divide-[hsl(var(--border))]">
          {c.steps.map(step => {
            const done = !!step.done_at;
            const may = done ? step.can_untick : step.can_tick;
            const saving = tick.isPending && tick.variables.id === step.id;
            const place = c.is_mine && !done ? PLACES[step.ticked_by] : undefined;
            return (
              <li key={step.id} className="p-4 flex items-start gap-3">
                <button
                  type="button" role="checkbox" aria-checked={done} aria-label={step.title} disabled={!may}
                  onClick={() => { if (!tick.isPending) tick.mutate(step); }} title={may ? (done ? 'Not done after all' : 'Done') : undefined}
                  className="shrink-0 -m-2 p-2 cursor-pointer disabled:cursor-default outline-none group"
                >
                  <span className={`w-6 h-6 rounded-md border-2 flex items-center justify-center transition-colors group-focus-visible:ring-2 group-focus-visible:ring-primary-color group-focus-visible:ring-offset-2 group-focus-visible:ring-offset-background ${
                    done ? 'bg-primary-color border-primary-color text-primary-foreground'
                      : may ? 'border-primary-color group-hover:bg-primary-color/10' : 'border-[hsl(var(--border))] bg-muted/40'}`}>
                    {saving ? <Loader2 size={14} className="animate-spin" /> : done && <Check size={16} strokeWidth={3} />}
                  </span>
                </button>
                <div className="flex-1 min-w-0 flex flex-col sm:flex-row sm:items-start gap-x-6 gap-y-2">
                  <div className="flex-1 min-w-0 space-y-1">
                    <p className={`font-medium break-words ${done ? 'text-muted-foreground' : ''}`}>{step.title}</p>
                    {step.details && !done && <p className="text-sm text-muted-foreground break-words whitespace-pre-line">{step.details}</p>}
                    {step.link && (
                      <a href={step.link} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-sm text-primary hover:underline break-all">
                        <ExternalLink size={14} className="shrink-0" aria-hidden /> Open the link<span className="sr-only"> for {step.title}, in a new tab</span>
                      </a>
                    )}
                    {place && <Link to={place.to} className="block text-sm text-primary hover:underline">{place.label}</Link>}
                  </div>
                  <div className="sm:w-56 shrink-0 space-y-1 text-sm text-muted-foreground">
                    {done ? (
                      <p className="break-words">Done {formatDate(step.done_at, false)}, ticked by {step.done_by_name ?? 'VOCHE'}</p>
                    ) : (
                      <>
                        <p className="flex flex-wrap items-center gap-2">Due {dayText(step.due_date)} {step.overdue && <ToneBadge tone="red">Late</ToneBadge>}</p>
                        <p className="break-words">{whoTicks(step, c)}</p>
                      </>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      </Card>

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
