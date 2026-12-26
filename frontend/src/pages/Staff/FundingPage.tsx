import { useState, type ReactNode } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, ArrowLeft, ExternalLink, FileText, Pencil, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Label } from '../../components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type FundingCall, type FundingChoice, type FundingStage } from '../../services/staffService';
import { DecisionDialog, EmptyState, ToneBadge } from '../Admin/AdminParts';
import { formatDate, useDialogClasses } from '../Admin/adminUtils';
import FundingDialog from './FundingDialog';
import { ALL_STAGES, deadlineNews, STAGES } from './fundingStages';
import { dayText, STAFF_KEY } from './staffRoles';

/** One call for proposals, with everything the team knows about it. */
export default function FundingPage({ call: c, people, severalBodies, onBack }: {
  call?: FundingCall; people: FundingChoice[]; severalBodies: boolean; onBack: () => void;
}) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [open, setOpen] = useState<'edit' | 'remove' | null>(null);
  const setStage = useMutation({
    mutationFn: (stage: FundingStage) => staffService.setFundingStage(c!.id, stage),
    onSuccess: async (_, stage) => { await queryClient.invalidateQueries({ queryKey: STAFF_KEY }); toast.success(`The stage is ${STAGES[stage].label} now`); },
    onError: (err) => handleError(err, 'The stage could not be changed.'),
  });
  const remove = useMutation({
    mutationFn: () => staffService.removeFundingCall(c!.id),
    onSuccess: () => { toast.success('The call is removed'); onBack(); queryClient.invalidateQueries({ queryKey: STAFF_KEY }); },
    onError: (err) => { handleError(err, 'The call could not be removed.'); setOpen(null); },
  });
  const back = <Button variant="ghost" size="sm" onClick={onBack} className="-ml-2"><ArrowLeft /> All calls</Button>;

  if (!c) {
    return (
      <div className="space-y-4">
        {back}
        <EmptyState icon={<AlertTriangle size={22} />} title="This call is not here" text="It was removed, or it is not of your body." />
      </div>
    );
  }
  const news = deadlineNews(c);
  const day = (value?: string | null) => value && <>{dayText(value)} {news && value === c.next_deadline && <ToneBadge tone={news.tone}>{news.text}</ToneBadge>}</>;
  const facts: [string, ReactNode][] = [
    ['Body', severalBodies && c.body_name],
    ['Funder', c.funder],
    ['Call ID', c.call_ref],
    [c.second_deadline ? 'First deadline' : 'Deadline', day(c.deadline) || 'No date yet'],
    ['Second deadline', day(c.second_deadline)],
    ['Focal points', c.people.map(p => p.full_name).join(', ') || 'Nobody yet'],
    ['Expected budget', c.budget],
    ['Coordinator', c.coordinator],
    ['Partners', c.partners],
    ['Work packages', c.work_packages],
    ['Notes', c.notes],
  ];

  return (
    <section className="space-y-6 max-w-3xl">
      {back}
      <header className="space-y-3">
        <ToneBadge tone={STAGES[c.stage].tone}>{STAGES[c.stage].label}</ToneBadge>
        <h2 className="text-xl font-semibold break-words">{c.title}</h2>
        {(c.link || c.proposal_link) && (
          <div className="flex flex-wrap gap-2">
            {c.link && <Button asChild size="sm"><a href={c.link} target="_blank" rel="noopener noreferrer"><ExternalLink /> Open the call</a></Button>}
            {c.proposal_link && <Button asChild size="sm" variant="outline"><a href={c.proposal_link} target="_blank" rel="noopener noreferrer"><FileText /> Open our proposal</a></Button>}
          </div>
        )}
      </header>

      {c.can_edit && (
        <Card className={`p-5 flex flex-col gap-3 ${c.passed ? 'border-primary-color/40 bg-primary-color/5' : ''}`}>
          <div className="space-y-2">
            <Label htmlFor="funding-stage">{c.passed ? 'The deadline has passed. How did it go?' : 'Stage'}</Label>
            <Select value={c.stage} onValueChange={stage => { if (stage && stage !== c.stage) setStage.mutate(stage as FundingStage); }} disabled={setStage.isPending}>
              <SelectTrigger id="funding-stage" className="w-full sm:w-72" aria-describedby="funding-stage-hint"><SelectValue /></SelectTrigger>
              <SelectContent className={classes.menu}>
                {ALL_STAGES.map(s => <SelectItem key={s} value={s} className={`cursor-pointer ${classes.option}`}>{STAGES[s].label}</SelectItem>)}
              </SelectContent>
            </Select>
            <p id="funding-stage-hint" className="text-sm text-muted-foreground">{STAGES[c.stage].hint}</p>
          </div>
        </Card>
      )}

      <Card className="p-5 flex flex-col gap-4">
        <dl className="grid gap-3 text-sm">
          {facts.filter(([, value]) => value).map(([label, value]) => (
            <div key={label} className="grid gap-x-4 sm:grid-cols-[8.5rem_minmax(0,1fr)]">
              <dt className="text-muted-foreground">{label}</dt>
              <dd className="min-w-0 break-words whitespace-pre-line">{value}</dd>
            </div>
          ))}
        </dl>
        {c.can_edit && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={() => setOpen('edit')}><Pencil /> Change</Button>
            <Button variant="outline" size="sm" onClick={() => setOpen('remove')}><Trash2 /> Remove</Button>
          </div>
        )}
        <p className="text-sm text-muted-foreground">
          Added by {c.author_name ?? 'the IT department'} on {formatDate(c.created_at, false)}{c.edited_at && `, last changed on ${formatDate(c.edited_at, false)}`}
        </p>
      </Card>

      {open === 'edit' && <FundingDialog call={c} people={people} onClose={() => setOpen(null)} />}
      <DecisionDialog
        config={open === 'remove' ? {
          title: 'Remove this call?', description: `It is removed for everyone, and can't be brought back. If you only decided not to go for it, choose the stage ${STAGES.no_go.label} instead.`,
          confirmLabel: 'Remove', destructive: true, reason: 'none',
        } : null}
        pending={remove.isPending} onCancel={() => setOpen(null)} onConfirm={() => remove.mutate()}
      />
    </section>
  );
}
