import { useId, useState, type ChangeEvent } from 'react';
import { ClipboardPaste, Download, FileText, Upload, X } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { saveFile } from '../../lib/saveFile';
import type { ImportListKind } from '../../services/staffService';
import { emptySheet, LIST_NAMES, MAX_SIZE, textOf } from './importLists';

export interface ListText { name: string; text: string }

/** One of the lists: a CSV file, or rows copied out of a sheet. */
export default function ImportList({ list, value, onChange, onRemove }: {
  list: ImportListKind; value?: ListText; onChange: (text: ListText) => void; onRemove: () => void;
}) {
  const id = useId();
  const [pasting, setPasting] = useState(false);
  const [pasted, setPasted] = useState('');
  const [problem, setProblem] = useState('');
  const { title, text } = LIST_NAMES[list.key];

  const choose = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setProblem('');
    try {
      if (file.size > MAX_SIZE) throw new Error('This file is larger than 2 MB. Is it the right one?');
      const read = await textOf(file);
      if (!read.trim()) throw new Error('This file is empty.');
      setPasting(false);
      onChange({ name: file.name, text: read });
    } catch (err) {
      setProblem(err instanceof Error ? err.message : 'This file could not be read.');
    }
  };

  return (
    <Card className="p-5 h-full flex flex-col gap-4">
      <div className="space-y-1">
        <h3 className="font-semibold">{title}</h3>
        <p className="text-sm text-muted-foreground">{text}</p>
      </div>

      {value ? (
        <div className="flex items-center gap-2 rounded-lg border border-primary-color/40 bg-primary-color/5 p-2 pl-3 text-sm">
          <FileText size={16} className="shrink-0 text-primary-color" aria-hidden />
          <span className="flex-1 min-w-0 break-words font-medium">{value.name}</span>
          <Button variant="ghost" size="icon" onClick={onRemove} aria-label={`Take ${value.name} out`}><X /></Button>
        </div>
      ) : pasting ? (
        <div className="space-y-2">
          <Label htmlFor={`${id}-text`}>The rows, with the names of the columns above them</Label>
          <Textarea id={`${id}-text`} value={pasted} onChange={e => setPasted(e.target.value)} rows={5} maxLength={MAX_SIZE} autoFocus spellCheck={false} className="font-mono text-xs md:text-xs whitespace-pre" />
          <div className="flex flex-wrap gap-2">
            <Button size="sm" disabled={!pasted.trim()} onClick={() => { onChange({ name: 'Pasted rows', text: pasted }); setPasting(false); setPasted(''); }}>Use these rows</Button>
            <Button size="sm" variant="outline" onClick={() => setPasting(false)}>Cancel</Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" asChild>
            <label className="cursor-pointer focus-within:ring-[3px] focus-within:ring-ring">
              <Upload /> Choose a CSV file
              <input type="file" accept=".csv,.tsv,.txt,text/csv" onChange={choose} className="sr-only" aria-label={`Choose a CSV file: ${title}`} />
            </label>
          </Button>
          <Button variant="outline" size="sm" onClick={() => { setProblem(''); setPasting(true); }}><ClipboardPaste /> Paste rows</Button>
        </div>
      )}
      {problem && <p role="alert" className="text-sm text-destructive">{problem}</p>}

      <details className="mt-auto text-sm">
        <summary className="cursor-pointer text-muted-foreground hover:text-foreground">Which columns can it have?</summary>
        <ul className="mt-3 space-y-1.5">
          {list.columns.map(c => (
            <li key={c.label}>
              <span className="font-medium">{c.label}</span>{c.needed && <span className="text-muted-foreground"> (needed)</span>}
              {c.hint && <span className="text-muted-foreground">: {c.hint}</span>}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-muted-foreground">The order doesn't matter, and VOCHE knows other names for them too, such as "Role" for the job title.</p>
        <Button variant="outline" size="sm" className="mt-3" onClick={() => saveFile(emptySheet(list.columns), `voche-${list.key}.csv`)}><Download /> Empty sheet</Button>
      </details>
    </Card>
  );
}
