import { useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { toast } from 'sonner';
import { AlertTriangle, ArrowLeft, Check, Clock, Download, ExternalLink, ListChecks, Loader2, MessageSquareWarning } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type Agreement, type StaffMe } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards, ToneBadge, type DecisionConfig } from '../Admin/AdminParts';
import { formatDate } from '../Admin/adminUtils';
import AgreementForm from './AgreementForm';
import SignBox, { problemOf, shownOnThePage } from './SignBox';
import { AGREEMENT_STATES, agreementNews, CONTRACT_TYPES, dayText, LEARNING_TYPES, STAFF_KEY } from './staffRoles';

const ASK_FOR_CHANGES: DecisionConfig = {
  title: 'Ask for changes?',
  description: 'The agreement goes back to its writer with your comment. They edit it, and everyone signs again.',
  confirmLabel: 'Send back',
  reason: 'required',
  reasonLabel: 'What should change',
  reasonHint: 'Deliverable 2 needs an earlier date',
};

/** One agreement: the person writes it, their lead and HR read and sign it. */
export default function AgreementPage({ id, me, onBack }: { id: string; me: StaffMe; onBack: () => void }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const key = [...STAFF_KEY, 'agreement', id];
  const agreement = useQuery({ queryKey: key, queryFn: () => staffService.agreement(id), retry: false, staleTime: 0 }); // others sign it too
  const changed = (result: Agreement) => {
    queryClient.setQueryData(key, result);
    queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'agreements'] });
    queryClient.invalidateQueries({ queryKey: [...STAFF_KEY, 'me'] }); // how many wait for me
    window.scrollTo({ top: 0 });
  };
  const pdf = useMutation({
    mutationFn: staffService.saveAgreementPdf,
    onError: () => handleError(null, 'The PDF could not be downloaded. Try again.'),
  });
  const back = <Button variant="ghost" size="sm" onClick={onBack} className="-ml-2"><ArrowLeft /> All agreements</Button>;

  if (agreement.isLoading) return <LoadingCards />;
  const a = agreement.data;
  if (!a) {
    return (
      <div className="space-y-4">
        {back}
        <EmptyState icon={<AlertTriangle size={22} />} title="This agreement can't be opened" text={problemOf(agreement.error)[0]} />
      </div>
    );
  }

  return (
    <section className="space-y-6 max-w-3xl">
      {back}
      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <h2 className="text-xl font-semibold break-words">{a.is_mine ? 'My goals and learning agreement' : a.full_name}</h2>
          <ToneBadge tone={AGREEMENT_STATES[a.status].tone}>{AGREEMENT_STATES[a.status].label}</ToneBadge>
        </div>
        <p className="text-sm text-muted-foreground">{agreementNews(a)}</p>
        {a.is_mine && (a.status === 'waiting_for_lead' || a.status === 'waiting_for_hr') && (
          <p className="text-sm text-muted-foreground">VOCHE doesn't send emails yet, so let them know that it is waiting.</p>
        )}
        {a.imported_at && (
          <p className="text-sm text-muted-foreground">
            {a.status !== 'approved' ? "HR copied this from the list they had before VOCHE. Check it, complete it and sign it here."
              : `Signed before VOCHE. HR copied the names and dates from their list on ${formatDate(a.imported_at, false)}.${a.old_link ? '' : ' The signed PDF is not in VOCHE. Ask HR for it.'}`}
          </p>
        )}
        {a.status === 'approved' && (
          <div className="flex flex-wrap gap-2">
            {!a.imported_at ? (
              <Button onClick={() => pdf.mutate(a)} disabled={pdf.isPending}>
                {pdf.isPending ? <Loader2 className="animate-spin" /> : <Download />} Download the PDF
              </Button>
            ) : a.old_link && (
              <Button asChild><a href={a.old_link} target="_blank" rel="noopener noreferrer"><ExternalLink /> Open the signed PDF</a></Button>
            )}
            <Button variant="outline" asChild><Link to="/staff?tab=tasks"><ListChecks /> See the tasks</Link></Button>
          </div>
        )}
      </header>

      {a.changes_text && a.status !== 'approved' && (
        <Card className="p-4 border-amber-500/40 bg-amber-500/10 flex flex-col gap-1">
          <p className="text-sm font-semibold flex items-center gap-2">
            <MessageSquareWarning size={16} className="shrink-0" aria-hidden /> {a.changes_by} asked for changes on {formatDate(a.changes_at, false)}
          </p>
          <p className="text-sm whitespace-pre-line break-words">{a.changes_text}</p>
        </Card>
      )}

      <Details agreement={a} />
      {a.step === 'person'
        ? <AgreementForm key={a.round} agreement={a} onChange={changed} />
        : <><Text agreement={a} /><Signatures agreement={a} /><Decide key={a.round} agreement={a} me={me} onChange={changed} /></>}
    </section>
  );
}

function Details({ agreement: a }: { agreement: Agreement }) {
  const rows: [string, ReactNode][] = [
    ['Role', a.job_title], ['Department', a.department_name], ['Body', a.body_name ?? 'All bodies'],
    ['Contract', a.contract_type && CONTRACT_TYPES[a.contract_type]], ['Start date', dayText(a.start_date)],
    ['Lead', a.lead_signature ?? a.lead_name], ['HR contact', a.hr_signature ?? a.hr_name],
  ];
  return (
    <Card className="p-5 flex flex-col gap-3">
      <dl className="grid gap-x-6 gap-y-2.5 sm:grid-cols-2 text-sm">
        {rows.map(([label, value]) => (
          <div key={label} className="flex gap-3">
            <dt className="text-muted-foreground w-24 shrink-0">{label}</dt>
            <dd className="min-w-0 break-words">{value || <span className="text-muted-foreground">Not filled in</span>}</dd>
          </div>
        ))}
      </dl>
      {a.step === 'person' && <p className="text-sm text-muted-foreground">HR fills these in. Tell them if something is wrong.</p>}
    </Card>
  );
}

function Text({ agreement: a }: { agreement: Agreement }) {
  return (
    <>
      {a.summary && (
        <section className="space-y-2">
          <h3 className="font-semibold">Role and tasks</h3>
          <p className="whitespace-pre-line break-words">{a.summary}</p>
        </section>
      )}
      <section className="space-y-3">
        <h3 className="font-semibold">Deliverables</h3>
        {a.deliverables.length === 0 && <p className="text-sm text-muted-foreground">There were none in HR's list.</p>}
        <ol className="space-y-3">
          {a.deliverables.map((d, i) => (
            <li key={i}>
              <Card className="p-4 flex flex-col gap-1">
                <p className="font-medium break-words whitespace-pre-line">{i + 1}. {d.what}</p>
                {d.done_when && <p className="text-sm text-muted-foreground break-words">Done when: {d.done_when}</p>}
                <p className="text-sm text-muted-foreground">Target date: {dayText(d.target_date)}</p>
              </Card>
            </li>
          ))}
        </ol>
      </section>
      {a.learning_goals.length > 0 && (
        <section className="space-y-3">
          <h3 className="font-semibold">Learning goals</h3>
          <ol className="space-y-2">
            {a.learning_goals.map((g, i) => (
              <li key={i} className="break-words">{i + 1}. {g.goal} {g.type && <ToneBadge tone="gray">{LEARNING_TYPES[g.type]}</ToneBadge>}</li>
            ))}
          </ol>
        </section>
      )}
    </>
  );
}

function Signatures({ agreement: a }: { agreement: Agreement }) {
  const rows: [string, string | null | undefined, string | null | undefined][] = [
    [a.full_name, a.person_signature, a.person_signed_at], ['Lead', a.lead_signature, a.lead_signed_at], ['HR', a.hr_signature, a.hr_signed_at],
  ];
  return (
    <section className="space-y-3">
      <h3 className="font-semibold">Signatures</h3>
      <Card className="divide-y divide-[hsl(var(--border))]">
        {rows.map(([who, name, at], i) => (
          <div key={i} className="p-3 px-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
            {name ? <Check size={16} className="text-primary-color shrink-0" aria-hidden /> : <Clock size={16} className="text-muted-foreground shrink-0" aria-hidden />}
            <span className="w-32 break-words text-muted-foreground">{i === 0 ? 'Staff member' : who}</span>
            <span className="flex-1 min-w-32 break-words">{name ?? (a.imported_at ? "The name is not in HR's list" : 'Not signed yet')}</span>
            {at && <span className="text-muted-foreground">{formatDate(at, !a.imported_at)}</span>}
          </div>
        ))}
      </Card>
    </section>
  );
}

/** For the lead or HR when it is their turn. */
function Decide({ agreement: a, me, onChange }: { agreement: Agreement; me: StaffMe; onChange: (agreement: Agreement) => void }) {
  const [asking, setAsking] = useState(false);
  const decide = useMutation({
    mutationFn: (answer: { signature: string } | { comment: string }) => staffService.decideAgreement(a, answer),
    onSuccess: result => {
      toast.success(result.status === 'changes_requested' ? `Sent back to ${a.full_name}` : result.status === 'approved' ? 'Approved. The PDF is ready' : 'Signed. HR is next');
      onChange(result);
    },
    onError: shownOnThePage,
    onSettled: () => setAsking(false),
  });

  if (a.step !== 'lead' && a.step !== 'hr') {
    return a.status === 'waiting_for_hr' && me.hr && !a.is_mine
      ? <p className="text-sm text-muted-foreground">You signed this as the lead, so someone else from HR has to approve it.</p>
      : null;
  }
  const unknown = a.step === 'hr' && (!a.job_title || !a.contract_type || !a.start_date);
  return (
    <>
      <SignBox
        title={a.step === 'lead' ? 'Sign as the lead' : 'Approve as HR'}
        text={unknown ? (
          <>The role, contract type and start date are part of the PDF. Fill them in first in the <Link to="/staff?tab=directory" className="text-primary hover:underline">staff directory</Link>.</>
        ) : a.step === 'lead'
          ? 'After you, HR approves it.'
          : 'This is the last signature. The PDF is made, and the agreement can\'t change after that.'}
        name={a.sign_as ?? ''} button={a.step === 'lead' ? 'Approve and sign' : 'Give final approval'} pending={decide.isPending}
        problems={problemOf(decide.error)} onSign={signature => decide.mutate({ signature })}
      >
        <Button type="button" variant="outline" onClick={() => setAsking(true)} disabled={decide.isPending}>Ask for changes</Button>
      </SignBox>
      <DecisionDialog
        config={asking ? ASK_FOR_CHANGES : null}
        pending={decide.isPending}
        onCancel={() => setAsking(false)}
        onConfirm={({ reason }) => decide.mutate({ comment: reason })}
      />
    </>
  );
}
