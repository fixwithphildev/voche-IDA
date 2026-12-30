import { useMemo } from 'react';
import { allLanguages } from '../../utils/places';
import { NativeSelect } from '../ui/native-select';

/** The language most people write in, as an ISO code. */
export function LanguageSelect({ id, value, onChange, hint }: { id: string; value: string; onChange: (code: string) => void; hint?: string }) {
  const languages = useMemo(allLanguages, []);
  return (
    <NativeSelect id={id} className="sm:max-w-xs" value={value} aria-describedby={hint} onChange={e => onChange(e.target.value)}>
      {languages.map(({ code, name }) => <option key={code} value={code}>{name}</option>)}
    </NativeSelect>
  );
}
