import type { ReactNode } from 'react';
import { Check, ExternalLink, Loader2 } from 'lucide-react';
import { Card } from '../../components/ui/card';
import { ToneBadge } from '../Admin/AdminParts';
import { formatDate } from '../Admin/adminUtils';
import { dayText } from './staffRoles';

export interface AnyStep {
  title: string;
  details?: string | null;
  link?: string | null;
  due_date: string;
  overdue: boolean;
  done_at?: string | null;
  done_by_name?: string | null;
  can_tick: boolean;
  can_untick: boolean;
}

/** How many steps are done, as a bar and in words. */
export function Progress({ steps }: { steps: Pick<AnyStep, 'done_at'>[] }) {
  const done = steps.filter(s => s.done_at).length;
  return (
    <div className="flex items-center gap-3">
      <div className="h-2 flex-1 rounded-full bg-muted overflow-hidden" aria-hidden>
        <div className="h-full rounded-full bg-primary-color transition-[width]" style={{ width: `${(done / Math.max(1, steps.length)) * 100}%` }} />
      </div>
      <p className="text-sm whitespace-nowrap">{done} of {steps.length} done</p>
    </div>
  );
}

/** The steps of someone who joins or leaves, with a box to tick for those who may. */
export default function ChecklistSteps<S extends AnyStep>({ steps, idOf, saving, onTick, whoTicks, doneText, place }: {
  steps: S[]; idOf: (step: S) => string;
  /** The step that is being saved */
  saving?: string; onTick: (step: S) => void;
  /** Whose move it is, for a step that is still open */
  whoTicks: (step: S) => string | null;
  doneText: (step: S) => string;
  /** Where to go to do it */
  place?: (step: S) => ReactNode;
}) {
  return (
    <Card>
      <ul className="divide-y divide-[hsl(var(--border))]">
        {steps.map(step => {
          const done = !!step.done_at;
          const may = done ? step.can_untick : step.can_tick;
          return (
            <li key={idOf(step)} className="p-4 flex items-start gap-3">
              <button
                type="button" role="checkbox" aria-checked={done} aria-label={step.title} disabled={!may}
                onClick={() => { if (!saving) onTick(step); }} title={may ? (done ? 'Not done after all' : 'Done') : undefined}
                className="shrink-0 -m-2 p-2 cursor-pointer disabled:cursor-default outline-none group"
              >
                <span className={`w-6 h-6 rounded-md border-2 flex items-center justify-center transition-colors group-focus-visible:ring-2 group-focus-visible:ring-primary-color group-focus-visible:ring-offset-2 group-focus-visible:ring-offset-background ${
                  done ? 'bg-primary-color border-primary-color text-primary-foreground'
                    : may ? 'border-primary-color group-hover:bg-primary-color/10' : 'border-[hsl(var(--border))] bg-muted/40'}`}>
                  {saving === idOf(step) ? <Loader2 size={14} className="animate-spin" /> : done && <Check size={16} strokeWidth={3} />}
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
                  {!done && place?.(step)}
                </div>
                <div className="sm:w-56 shrink-0 space-y-1 text-sm text-muted-foreground">
                  {done ? (
                    <p className="break-words">Done {formatDate(step.done_at, false)}{doneText(step)}</p>
                  ) : (
                    <>
                      <p className="flex flex-wrap items-center gap-2">Due {dayText(step.due_date)} {step.overdue && <ToneBadge tone="red">Late</ToneBadge>}</p>
                      <p className="break-words">{whoTicks(step)}</p>
                    </>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
