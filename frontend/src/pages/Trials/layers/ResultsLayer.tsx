import { ClipboardList } from 'lucide-react';
import { Card } from '../../../components/ui/card';
import { formatDay } from '../../../utils/date';
import type { TrialPage } from '../../../types/db';
import { EmptyPanel, Layer, PANEL } from './Layer';

/** The record is free-form: "final_report_url" reads as "Final report url". */
const fieldName = (key: string) => key.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase());

function FieldValue({ value }: { value: unknown }) {
  const text = typeof value === 'object' && value !== null ? JSON.stringify(value) : String(value);
  if (/^https?:\/\//.test(text)) {
    return (
      <a href={text} target="_blank" rel="noopener noreferrer" className="text-primary-color underline break-all">
        {text}
      </a>
    );
  }
  return <span className="break-words">{typeof value === 'boolean' ? (value ? 'Yes' : 'No') : text}</span>;
}

function whenToExpect({ estimated_completion: end, status }: TrialPage): string {
  const general = 'Results are usually shared after the trial ends.';
  if (status === 'Terminated') return 'This trial was stopped early. The trial team can tell you whether results will be shared.';
  if (!end) return `${general} No end date has been given yet.`;
  const over = status === 'Completed' || new Date(`${end.slice(0, 10)}T00:00:00`) < new Date();
  return `${general} This trial ${over ? 'was due to end' : 'is expected to end'} on ${formatDay(end)}.`;
}

/** Layer 4: what was found, in plain words, and what the sponsor recorded. */
export function ResultsLayer({ trial }: { trial: TrialPage }) {
  const record = Object.entries(trial.sponsor_completion_record ?? {}).filter(([, value]) => value != null && value !== '');
  const summary = trial.lay_results_summary;
  return (
    <Layer id="results" title="Results" icon={ClipboardList}>
      {!summary && record.length === 0 ? (
        <EmptyPanel>
          <p className="font-bold text-base mb-1">No results yet</p>
          <p className="text-muted-foreground">{whenToExpect(trial)}</p>
        </EmptyPanel>
      ) : (
        <Card className={`p-6 space-y-5 ${PANEL}`}>
          {summary && <p className="leading-relaxed whitespace-pre-line">{summary}</p>}
          {record.length > 0 && (
            <div className="space-y-2">
              <h3 className="font-bold">Sponsor completion record</h3>
              <dl className="space-y-2 text-sm">
                {record.map(([key, value]) => (
                  <div key={key} className="grid sm:grid-cols-3 gap-1">
                    <dt className="text-muted-foreground">{fieldName(key)}</dt>
                    <dd className="sm:col-span-2"><FieldValue value={value} /></dd>
                  </div>
                ))}
              </dl>
            </div>
          )}
        </Card>
      )}
    </Layer>
  );
}
