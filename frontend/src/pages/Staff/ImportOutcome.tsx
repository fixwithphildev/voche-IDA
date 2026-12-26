import { AlertTriangle } from 'lucide-react';
import { Card } from '../../components/ui/card';
import type { ImportedList, ImportOutcome as Outcome, ImportRow } from '../../services/staffService';
import { ToneBadge } from '../Admin/AdminParts';
import type { Tone } from '../Admin/adminUtils';
import { LIST_NAMES } from './importLists';

const RESULTS: { key: ImportRow['result']; label: string; tone: Tone }[] = [
  { key: 'new', label: 'new', tone: 'green' }, { key: 'changed', label: 'completed', tone: 'blue' },
  { key: 'same', label: 'in VOCHE already', tone: 'gray' }, { key: 'left_out', label: 'left out', tone: 'red' },
];

/** What happens to every row of the lists: what needs a look first, and the rest on request. */
export default function ImportOutcome({ outcome }: { outcome: Outcome }) {
  return (
    <div className="space-y-4" aria-live="polite">
      <h2 className="text-lg font-semibold">{outcome.saved ? 'What was imported' : 'What will happen'}</h2>
      {outcome.lists.map(list => <ListOutcome key={list.key} list={list} />)}
    </div>
  );
}

function ListOutcome({ list }: { list: ImportedList }) {
  const unknown = list.columns.filter(c => !c.read_as);
  const leftOut = list.rows.filter(r => r.result === 'left_out');
  const remarks = list.rows.filter(r => r.result !== 'left_out' && r.notes.length > 0);
  return (
    <Card className="p-5 flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h3 className="font-semibold">{LIST_NAMES[list.key].title}</h3>
        {RESULTS.filter(r => list[r.key] > 0).map(r => <ToneBadge key={r.key} tone={r.tone}>{list[r.key]} {r.label}</ToneBadge>)}
      </div>
      {list.problem && (
        <p role="alert" className="text-sm flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3">
          <AlertTriangle size={16} className="shrink-0 mt-0.5" aria-hidden /> <span>This list can't be read. {list.problem}</span>
        </p>
      )}
      {unknown.length > 0 && !list.problem && (
        <p className="text-sm text-muted-foreground break-words">VOCHE doesn't know {unknown.length === 1 ? 'this column' : 'these columns'}, so it stays out: {unknown.map(c => c.name).join(', ')}.</p>
      )}
      {leftOut.length > 0 && <Rows title="Left out" rows={leftOut} />}
      {remarks.length > 0 && <Rows title="Good to know" rows={remarks} />}
      {list.rows.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted-foreground hover:text-foreground">{list.rows.length === 1 ? 'Show the row' : `Show all ${list.rows.length} rows`}</summary>
          <div className="mt-3"><Rows rows={list.rows} withResult /></div>
        </details>
      )}
      {list.columns.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted-foreground hover:text-foreground">How the columns were read</summary>
          <ul className="mt-3 space-y-1">
            {list.columns.map((c, i) => (
              <li key={i} className="break-words">{c.name}: <span className={c.read_as ? 'font-medium' : 'text-muted-foreground'}>{c.read_as ?? 'not used'}</span></li>
            ))}
          </ul>
        </details>
      )}
    </Card>
  );
}

function Rows({ title, rows, withResult }: { title?: string; rows: ImportRow[]; withResult?: boolean }) {
  return (
    <div className="space-y-2">
      {title && <h4 className="text-sm font-semibold">{title}</h4>}
      <ul className="divide-y divide-[hsl(var(--border))] rounded-lg border border-[hsl(var(--border))] max-h-96 overflow-y-auto" tabIndex={0} aria-label={title ?? 'All rows'}>
        {rows.map(r => {
          const result = RESULTS.find(x => x.key === r.result)!;
          return (
            <li key={r.line} className="p-3 text-sm space-y-1">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span className="text-muted-foreground w-16 shrink-0">Row {r.line}</span>
                <span className="font-medium break-words min-w-0">{r.label}</span>
                {withResult && <ToneBadge tone={result.tone}>{result.label}</ToneBadge>}
              </p>
              {withResult && r.about && <p className="text-muted-foreground break-words sm:pl-18">{r.about}</p>}
              {r.notes.map(note => <p key={note} className="break-words sm:pl-18">{note}</p>)}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
