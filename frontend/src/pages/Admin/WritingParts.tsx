import { useMemo, type ReactNode } from 'react';
import { AlertTriangle, ExternalLink, X } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { NativeSelect } from '../../components/ui/native-select';
import type { Audience, Language } from '../../types/blocks';
import { isAddress } from '../../utils/address';
import { allCountries } from '../../utils/places';
import { AUDIENCES, REQUEST_LANGUAGES, placeName } from '../../utils/requests';

/** The fields that topics and guides have in common. */

export function FormCard({ title, text, children }: { title: string; text?: string; children: ReactNode }) {
  return (
    <Card className="p-5 space-y-5">
      <div>
        <h3 className="font-semibold">{title}</h3>
        {text && <p className="text-sm text-muted-foreground">{text}</p>}
      </div>
      {children}
    </Card>
  );
}

export function CheckLine({ checked, onChange, children, hint }: {
  checked: boolean; onChange: (checked: boolean) => void; children: ReactNode; hint?: string;
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 text-sm">
      <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer accent-primary-color" checked={checked} onChange={e => onChange(e.target.checked)} />
      <span>{children}{hint && <span className="block text-muted-foreground">{hint}</span>}</span>
    </label>
  );
}

/** Two or more small buttons, of which one is pressed. */
export function Switcher<Id extends string>({ label, value, options, onChange }: {
  label: string; value: Id; options: { id: Id; label: string }[]; onChange: (id: Id) => void;
}) {
  return (
    <div className="flex flex-wrap gap-1 rounded-xl border border-border p-1" role="group" aria-label={label}>
      {options.map(option => (
        <button
          key={option.id} type="button" aria-pressed={value === option.id} onClick={() => onChange(option.id)}
          className={`min-h-9 cursor-pointer rounded-lg px-3 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${value === option.id ? 'bg-primary-color/10 text-primary-color' : 'text-muted-foreground hover:text-foreground'}`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

/** The last part of the address of the page. */
export function AddressField({ place, value, longest, onChange, isPublic }: {
  /** "guides" */
  place: string; value: string; longest: number; onChange: (value: string) => void;
  /** People may have kept links to it */
  isPublic: boolean;
}) {
  const wrong = value !== '' && !isAddress(value);
  return (
    <div className="space-y-2">
      <Label htmlFor="address">Address</Label>
      <div className="flex items-center gap-2">
        <span className="shrink-0 text-sm text-muted-foreground">/{place}/</span>
        <Input id="address" value={value} maxLength={longest} required spellCheck={false} autoCapitalize="none" aria-describedby="address-hint" aria-invalid={wrong} onChange={e => onChange(e.target.value)} />
      </div>
      <p id="address-hint" role={wrong ? 'alert' : undefined} className={`text-xs ${wrong ? 'text-destructive' : 'text-muted-foreground'}`}>
        {wrong ? 'Use only small letters a to z, numbers, and a hyphen between words.'
          : isPublic ? 'If you change it, links that people saved stop working.' : 'The last part of the link to the page.'}
      </p>
    </div>
  );
}

export function WhoItIsFor({ value, onChange, children }: {
  value: { audience: Audience; language: Language; place_codes: string[] };
  onChange: (some: Partial<{ audience: Audience; language: Language; place_codes: string[] }>) => void;
  children?: ReactNode;
}) {
  const countries = useMemo(allCountries, []);
  return (
    <FormCard title="Who it is for" text="People it fits see it higher in the lists. Nobody is shut out.">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="audience">Readers</Label>
          <NativeSelect id="audience" value={value.audience} onChange={e => onChange({ audience: e.target.value as Audience })}>
            {(Object.keys(AUDIENCES) as Audience[]).map(a => <option key={a} value={a}>{AUDIENCES[a]}</option>)}
          </NativeSelect>
        </div>
        <div className="space-y-2">
          <Label htmlFor="language">Language it is written in</Label>
          <NativeSelect id="language" value={value.language} onChange={e => onChange({ language: e.target.value as Language })}>
            {(Object.keys(REQUEST_LANGUAGES) as Language[]).map(l => <option key={l} value={l}>{REQUEST_LANGUAGES[l]}</option>)}
          </NativeSelect>
        </div>
      </div>
      <div className="space-y-2">
        <Label htmlFor="places">Countries</Label>
        <NativeSelect id="places" value="" onChange={e => { if (e.target.value) onChange({ place_codes: [...value.place_codes, e.target.value] }); }}>
          <option value="">{value.place_codes.length ? 'Add a country' : 'Anywhere, or choose a country'}</option>
          {countries.filter(c => !value.place_codes.includes(c.code)).map(c => <option key={c.code} value={c.code}>{c.name}</option>)}
        </NativeSelect>
        <Chosen label="Countries" items={value.place_codes.map(code => ({ id: code, name: placeName(code) }))} onRemove={code => onChange({ place_codes: value.place_codes.filter(c => c !== code) })} />
      </div>
      {children}
    </FormCard>
  );
}

/** What was chosen, with a button to take each one out again. */
export function Chosen({ label, items, onRemove }: { label: string; items: { id: string; name: string }[]; onRemove: (id: string) => void }) {
  if (!items.length) return null;
  return (
    <ul className="flex flex-wrap gap-2" aria-label={label}>
      {items.map(item => (
        <li key={item.id} className="flex min-w-0 items-center gap-1 rounded-full border border-border py-0.5 pl-3 pr-1 text-sm">
          <span className="min-w-0 break-words">{item.name}</span>
          <Button type="button" variant="ghost" size="icon" className="size-7 rounded-full" aria-label={`Take out ${item.name}`} onClick={() => onRemove(item.id)}><X /></Button>
        </li>
      ))}
    </ul>
  );
}

/** Someone else saved it while this text was being written. */
export function Outdated({ what, newest, onRestart }: { what: string; newest: string; onRestart: () => void }) {
  return (
    <Card className="flex flex-col gap-3 border-primary-color/40 bg-primary-color/5 p-5" role="alert">
      <p className="flex gap-2.5 text-sm">
        <AlertTriangle size={18} className="shrink-0 text-primary-color" aria-hidden="true" />
        <span>Someone else changed this {what} while you were writing. Copy what you wrote, start again from the newest text, and add it there.</span>
      </p>
      <div className="flex flex-wrap gap-2">
        <Button asChild size="sm" variant="outline"><a href={newest} target="_blank" rel="noopener noreferrer"><ExternalLink /> See the newest text</a></Button>
        <Button type="button" size="sm" variant="outline" onClick={onRestart}>Start again from it</Button>
      </div>
    </Card>
  );
}

/** What is still missing, next to the buttons, so that nobody wonders why they don't work. */
export function Missing({ problems }: { problems: string[] }) {
  if (!problems.length) return null;
  return <ul className="space-y-1 text-sm text-muted-foreground">{problems.map(p => <li key={p}>{p}</li>)}</ul>;
}
