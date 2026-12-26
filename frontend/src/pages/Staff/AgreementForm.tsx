import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2, Plus, Trash2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { staffService, type Agreement, type AgreementText, type LearningType } from '../../services/staffService';
import PickOne from './PickOne';
import SignBox, { problemOf, shownOnThePage } from './SignBox';
import { LEARNING_TYPES, STAFF_KEY } from './staffRoles';

// The same limits as the server (staff_agreement_service.py)
const DELIVERABLES = { min: 2, max: 5 };
const LEARNING_GOALS = { min: 1, max: 3 };

type Deliverable = AgreementText['deliverables'][number];
type LearningGoal = AgreementText['learning_goals'][number];
const noDeliverable: Deliverable = { what: '', done_when: '', target_date: null };
const noGoal: LearningGoal = { goal: '', type: null };

const atLeast = <T,>(rows: T[], min: number, empty: T): T[] =>
  [...rows, ...Array<T>(Math.max(0, min - rows.length)).fill(empty)];
const today = () => new Date().toLocaleDateString('en-CA'); // YYYY-MM-DD here

/** The person writes and signs. Saved with the button, before signing, and when they leave the page. */
export default function AgreementForm({ agreement: a, onChange }: { agreement: Agreement; onChange: (agreement: Agreement) => void }) {
  const queryClient = useQueryClient();
  const [summary, setSummary] = useState(a.summary ?? '');
  const [deliverables, setDeliverables] = useState(atLeast(a.deliverables, DELIVERABLES.min, noDeliverable));
  const [goals, setGoals] = useState(atLeast(a.learning_goals, LEARNING_GOALS.min, noGoal));
  const [missing, setMissing] = useState<string[]>([]);

  const text: AgreementText = { summary, deliverables, learning_goals: goals };
  const written = JSON.stringify(text);
  const [saved, setSaved] = useState(written);
  const unsaved = useRef<AgreementText | null>(null);
  useEffect(() => { unsaved.current = written === saved ? null : JSON.parse(written); }, [written, saved]);
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (unsaved.current) e.preventDefault(); };
    window.addEventListener('beforeunload', warn);
    return () => {
      window.removeEventListener('beforeunload', warn);
      const last = unsaved.current;
      if (!last) return;
      // Kept here at once: whoever comes straight back continues with this text
      queryClient.setQueryData<Agreement>([...STAFF_KEY, 'agreement', a.id], old => old && { ...old, ...last });
      staffService.saveAgreement(a.id, last)
        .catch(() => toast.error('Your last changes to the agreement could not be saved.'));
    };
  }, [a.id, queryClient]);

  const saveNow = async () => {
    const result = await staffService.saveAgreement(a.id, text);
    unsaved.current = null;
    setSaved(written);
    queryClient.setQueryData([...STAFF_KEY, 'agreement', a.id], result);
    return result;
  };
  const save = useMutation({ mutationFn: saveNow, onSuccess: () => { toast.success('Your draft is saved'); }, onError: shownOnThePage });
  const sign = useMutation({
    mutationFn: async (signature: string) => {
      setMissing([]);
      const result = await saveNow();
      return result.missing.length ? result : staffService.signAgreement(a.id, signature);
    },
    onSuccess: result => {
      setMissing(result.missing);
      if (result.missing.length) return;
      toast.success('Signed');
      onChange(result);
    },
    onError: shownOnThePage,
  });
  const busy = save.isPending || sign.isPending;
  const change = <T,>(rows: T[], set: (rows: T[]) => void, index: number) => (values: Partial<T>) =>
    set(rows.map((row, i) => (i === index ? { ...row, ...values } : row)));

  return (
    <div className="space-y-8">
      <section className="space-y-3">
        <div>
          <h3 className="font-semibold"><Label htmlFor="agreement-summary" className="text-base font-semibold">Your role and tasks</Label></h3>
          <p id="agreement-summary-hint" className="text-sm text-muted-foreground">What you will do, in a few sentences.</p>
        </div>
        <Textarea id="agreement-summary" aria-describedby="agreement-summary-hint" value={summary} onChange={e => setSummary(e.target.value)} maxLength={2000} rows={4} />
      </section>

      <Rows
        title="Deliverables" hint={`${DELIVERABLES.min} to ${DELIVERABLES.max} results you will achieve. For ongoing work, choose the day you will review it with your lead.`}
        one="deliverable" rows={deliverables} limits={DELIVERABLES} onAdd={() => setDeliverables([...deliverables, noDeliverable])}
        onRemove={i => setDeliverables(deliverables.filter((_, x) => x !== i))}
      >
        {(row, i) => {
          const set = change(deliverables, setDeliverables, i);
          const id = `deliverable-${i}`;
          return (
            <>
              <div className="space-y-2">
                <Label htmlFor={`${id}-what`}>What will be achieved</Label>
                <Textarea id={`${id}-what`} value={row.what} onChange={e => set({ what: e.target.value })} maxLength={500} rows={2} placeholder={i === 0 ? 'Publish a policy brief on access to malaria treatment' : undefined} />
              </div>
              <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
                <div className="space-y-2">
                  <Label htmlFor={`${id}-done`}>Done when</Label>
                  <Input id={`${id}-done`} value={row.done_when} onChange={e => set({ done_when: e.target.value })} maxLength={500} placeholder={i === 0 ? 'The brief is on the website' : undefined} />
                </div>
                <div className="space-y-2">
                  <Label htmlFor={`${id}-date`}>Target date</Label>
                  <Input id={`${id}-date`} type="date" min={today()} value={row.target_date ?? ''} onChange={e => set({ target_date: e.target.value || null })} />
                </div>
              </div>
            </>
          );
        }}
      </Rows>

      <Rows
        title="Learning goals" hint={`${LEARNING_GOALS.min} to ${LEARNING_GOALS.max} things you want to learn while you are here.`}
        one="learning goal" rows={goals} limits={LEARNING_GOALS} onAdd={() => setGoals([...goals, noGoal])}
        onRemove={i => setGoals(goals.filter((_, x) => x !== i))}
      >
        {(row, i) => {
          const set = change(goals, setGoals, i);
          return (
            <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
              <div className="space-y-2">
                <Label htmlFor={`goal-${i}`}>What you want to learn</Label>
                <Input id={`goal-${i}`} value={row.goal} onChange={e => set({ goal: e.target.value })} maxLength={500} placeholder={i === 0 ? 'Speaking in front of a large group' : undefined} />
              </div>
              <PickOne
                id={`goal-${i}-type`} label="How" none="Choose" value={row.type ?? ''} onChange={v => set({ type: (v || null) as LearningType | null })}
                options={Object.entries(LEARNING_TYPES).map(([id, name]) => ({ id, name }))}
              />
            </div>
          );
        }}
      </Rows>

      <div className="flex flex-wrap items-center gap-3">
        <Button variant="outline" onClick={() => save.mutate()} disabled={busy || written === saved}>
          {save.isPending && <Loader2 className="animate-spin" />} Save draft
        </Button>
        <p role="status" className="text-sm text-muted-foreground">
          {save.error ? problemOf(save.error)[0] : written === saved ? 'Everything is saved.' : 'You have changes that are not saved yet.'}
        </p>
      </div>

      {a.lead_name ? (
        <SignBox
          title="Sign and send"
          text={`It goes to ${a.lead_name}, your lead. After that HR approves it. You can't change it once you have signed, unless one of them asks you to.`}
          name={a.sign_as ?? a.full_name} button="Sign and send" pending={busy}
          problems={missing.length ? missing : problemOf(sign.error)} onSign={signature => sign.mutate(signature)}
        />
      ) : (
        <Card className="p-5 space-y-1">
          <h3 className="font-semibold">You can't sign it yet</h3>
          <p className="text-sm text-muted-foreground">
            You don't have a lead. Ask HR to add one in the staff directory. You can already write your agreement and save it.
          </p>
        </Card>
      )}
    </div>
  );
}

function Rows<T>({ title, hint, one, rows, limits, onAdd, onRemove, children }: {
  title: string; hint: string; one: string; rows: T[]; limits: { min: number; max: number };
  onAdd: () => void; onRemove: (index: number) => void; children: (row: T, index: number) => ReactNode;
}) {
  return (
    <section className="space-y-3">
      <div>
        <h3 className="font-semibold">{title}</h3>
        <p className="text-sm text-muted-foreground">{hint}</p>
      </div>
      {rows.map((row, i) => (
        <Card key={i} role="group" aria-label={`${title} ${i + 1}`} className="p-4 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-semibold text-primary-color">{i + 1}</span>
            {rows.length > limits.min && (
              <Button variant="ghost" size="sm" onClick={() => onRemove(i)} aria-label={`Remove ${one} ${i + 1}`}><Trash2 /> Remove</Button>
            )}
          </div>
          {children(row, i)}
        </Card>
      ))}
      {rows.length < limits.max && <Button variant="outline" size="sm" onClick={onAdd}><Plus /> Add a {one}</Button>}
    </section>
  );
}
