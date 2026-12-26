import { UserPlus, X } from 'lucide-react';
import { Button } from '../../components/ui/button';
import PickOne from './PickOne';

interface Person { staff_id: string; full_name: string; is_me?: boolean; works_there?: boolean }

/** Several people from a list, with their names below it to take them out again. */
export default function PickPeople({ id, label, chosen, choices, known = [], onChange, hint, waiting, nobody, all }: {
  id: string; label: string; chosen: string[]; choices: Person[];
  /** Those who were chosen before can stay, also when they are not a choice any more */
  known?: Person[];
  onChange: (chosen: string[]) => void; hint: string;
  /** Why there is nobody to choose yet */
  waiting?: string;
  nobody: string;
  /** Offer to add everyone who works there at once: "at GHFC" */
  all?: string;
}) {
  const names = new Map([...known, ...choices].map(p => [p.staff_id, p.full_name]));
  const left = choices.filter(p => !chosen.includes(p.staff_id));
  const team = all ? left.filter(p => p.works_there) : [];
  return (
    <div className="space-y-2">
      <PickOne
        id={id} label={label} none={waiting ?? (left.length ? 'Add someone' : nobody)} value=""
        onChange={person => { if (person) onChange([...chosen, person]); }}
        options={left.map(p => ({ id: p.staff_id, name: p.is_me ? `${p.full_name} (me)` : p.full_name }))} hint={hint}
      />
      {chosen.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label={label}>
          {chosen.map(person => (
            <li key={person} className="flex items-center gap-1 rounded-full border border-[hsl(var(--border))] pl-3 pr-1 py-0.5 text-sm">
              <span className="break-words min-w-0">{names.get(person)}</span>
              <Button type="button" variant="ghost" size="icon" className="size-7 rounded-full" aria-label={`Take ${names.get(person)} out`} onClick={() => onChange(chosen.filter(p => p !== person))}><X /></Button>
            </li>
          ))}
        </ul>
      )}
      {team.length > 1 && (
        <Button type="button" variant="outline" size="sm" onClick={() => onChange([...chosen, ...team.map(p => p.staff_id)])}>
          <UserPlus /> Add {choices.some(p => p.works_there && chosen.includes(p.staff_id)) ? 'the other' : 'all'} {team.length} {all}
        </Button>
      )}
    </div>
  );
}
