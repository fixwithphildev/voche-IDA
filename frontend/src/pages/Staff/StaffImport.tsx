import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Loader2, SearchCheck, Upload } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { staffService, type ImportListName, type ImportOutcome as Outcome, type StaffMe } from '../../services/staffService';
import { DecisionDialog, EmptyState, LoadingCards } from '../Admin/AdminParts';
import ImportList, { type ListText } from './ImportList';
import ImportOutcome from './ImportOutcome';
import { LIST_NAMES } from './importLists';
import PickOne from './PickOne';
import { problemOf, shownOnThePage } from './SignBox';
import { STAFF_KEY } from './staffRoles';

type Texts = Partial<Record<ImportListName, ListText>>;

/** HR brings in the lists they kept before VOCHE: first a check that saves nothing, then the import. */
export default function StaffImport({ me }: { me: StaffMe }) {
  const queryClient = useQueryClient();
  const [bodyId, setBodyId] = useState(me.bodies.length === 1 ? me.bodies[0].org_id : '');
  const [texts, setTexts] = useState<Texts>({});
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [asking, setAsking] = useState(false);
  const lists = useQuery({ queryKey: [...STAFF_KEY, 'import'], queryFn: staffService.importLists });

  const chosen = () => Object.fromEntries(Object.entries(texts).map(([name, list]) => [name, list.text]));
  const check = useMutation({
    mutationFn: () => staffService.checkImport(bodyId, chosen()),
    onSuccess: setOutcome,
    onError: shownOnThePage,
  });
  const save = useMutation({
    mutationFn: (fingerprint: string) => staffService.importStaff(bodyId, chosen(), fingerprint),
    onSuccess: async result => {
      setOutcome(result);
      setTexts({});
      window.scrollTo({ top: 0 });
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
    },
    onError: shownOnThePage,
    onSettled: () => setAsking(false),
  });
  /** What was checked is no longer what would be imported. */
  const change = (apply: () => void) => { apply(); setOutcome(null); check.reset(); save.reset(); };

  if (lists.isLoading) return <LoadingCards />;
  if (!lists.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load this page" text="Check your connection and try again." />;

  const body = me.bodies.find(b => b.org_id === bodyId);
  const comesIn = outcome?.lists.filter(l => l.new + l.changed > 0) ?? [];
  const problems = [...problemOf(check.error), ...problemOf(save.error)];

  if (outcome?.saved) {
    return (
      <section className="space-y-6">
        <Card className="p-5 flex flex-col gap-3 border-emerald-500/40 bg-emerald-500/10" role="status">
          <h2 className="text-lg font-semibold flex items-center gap-2"><CheckCircle2 size={20} className="shrink-0" aria-hidden /> The lists are in VOCHE</h2>
          <p className="text-sm">
            New people can't sign in yet. When someone is ready to start, make a code for them under{' '}
            <Link to="/staff?tab=people" className="font-medium underline underline-offset-2">People and access</Link> and give it to them.
          </p>
          <p className="text-sm">You can correct a row that was left out and import the same list again. What is in VOCHE already doesn't come in twice.</p>
          <div><Button variant="outline" onClick={() => change(() => {})}>Import another list</Button></div>
        </Card>
        <ImportOutcome outcome={outcome} />
      </section>
    );
  }

  return (
    <section className="space-y-6">
      <div className="space-y-1 max-w-2xl">
        <h2 className="text-lg font-semibold">Import HR's lists</h2>
        <p className="text-sm text-muted-foreground">
          Bring in the lists you kept before VOCHE, one body at a time. First you see what will happen, and nothing is saved until you agree.
          What is in VOCHE already stays: a list only adds what is missing.
        </p>
      </div>

      {me.bodies.length > 1 && (
        <div className="w-full sm:w-80">
          <PickOne
            id="import-body" label="Which body are the lists from?" none="Choose a body" value={bodyId} onChange={id => change(() => setBodyId(id))}
            options={me.bodies.map(b => ({ id: b.org_id, name: b.name }))}
          />
        </div>
      )}

      <ul className="grid gap-4 md:grid-cols-2">
        {lists.data.map(list => (
          <li key={list.key}>
            <ImportList
              list={list} value={texts[list.key]}
              onChange={text => change(() => setTexts(now => ({ ...now, [list.key]: text })))}
              onRemove={() => change(() => setTexts(({ [list.key]: _, ...others }) => others))}
            />
          </li>
        ))}
      </ul>

      {problems.length > 0 && (
        <div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm">{problems.map(p => <p key={p}>{p}</p>)}</div>
      )}

      {(!outcome || save.isError) && (
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => { save.reset(); check.mutate(); }} disabled={!bodyId || Object.keys(texts).length === 0 || check.isPending}>
            {check.isPending ? <Loader2 className="animate-spin" /> : <SearchCheck />} {check.isPending ? 'Checking' : 'Check the lists'}
          </Button>
          <p className="text-sm text-muted-foreground">
            {Object.keys(texts).length === 0 ? 'Add one list or more first.' : !bodyId ? 'Choose the body first.' : 'This saves nothing yet.'}
          </p>
        </div>
      )}

      {outcome && !save.isError && (
        <>
          <ImportOutcome outcome={outcome} />
          <Card className="p-5 flex flex-col items-start gap-3">
            {comesIn.length > 0 ? (
              <>
                <p className="text-sm">
                  Nothing is saved yet. If this looks right, import it for <strong>{body?.name}</strong>. If not, correct the list and choose it again.
                </p>
                <Button onClick={() => setAsking(true)} disabled={save.isPending}><Upload /> Import the lists</Button>
              </>
            ) : <p className="text-sm">There is nothing to import: everything is in VOCHE already, or was left out.</p>}
          </Card>
        </>
      )}

      <DecisionDialog
        config={asking && outcome ? {
          title: `Import for ${body?.name}?`,
          description: `${comesIn.map(l => `${LIST_NAMES[l.key].title}: ${[l.new && `${l.new} new`, l.changed && `${l.changed} completed`].filter(Boolean).join(', ')}`).join('. ')}. `
            + "New people can't sign in until they get a code, and nobody gets an email about this. You can't undo it in one step.",
          confirmLabel: 'Import', reason: 'none',
        } : null}
        pending={save.isPending} onCancel={() => setAsking(false)} onConfirm={() => { if (outcome) save.mutate(outcome.fingerprint); }}
      />
    </section>
  );
}
