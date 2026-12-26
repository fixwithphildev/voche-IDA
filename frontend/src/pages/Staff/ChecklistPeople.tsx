import { useMemo, useState, type ReactNode } from 'react';
import { Search } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import type { OnboardingStatus } from '../../services/staffService';
import { EmptyState, ToneBadge } from '../Admin/AdminParts';
import { useDialogClasses } from '../Admin/adminUtils';
import { Progress } from './ChecklistSteps';
import { ONBOARDING_STATES } from './staffRoles';

interface Person {
  staff_id: string;
  full_name: string;
  body_name?: string | null;
  department_name?: string | null;
  job_title?: string | null;
  status: OnboardingStatus;
  steps: { title: string; done_at?: string | null; my_turn: boolean }[];
}

export const waitsForMe = (p: Pick<Person, 'steps'>) => p.steps.filter(s => s.my_turn).length;

type Filter = 'unfinished' | 'turn' | 'late' | 'finished' | 'all';

const FILTERS: { id: Filter; label: string; has: (p: Person) => boolean }[] = [
  { id: 'unfinished', label: 'Not finished', has: p => p.status !== 'finished' },
  { id: 'turn', label: 'Waiting for me', has: p => waitsForMe(p) > 0 },
  { id: 'late', label: 'Late', has: p => p.status === 'late' },
  { id: 'finished', label: 'Finished', has: p => p.status === 'finished' },
  { id: 'all', label: 'All', has: () => true },
];

/** The checklists of several people who join or leave: what waits for me first, then what is late, then by day. */
export default function ChecklistPeople<P extends Person>({ people, icon, empty, severalBodies, dayOf, when, finishedText, onOpen }: {
  people: P[]; icon: ReactNode;
  /** When there is nobody at all */
  empty: { title: string; text: string };
  severalBodies: boolean; dayOf: (person: P) => string; when: (person: P) => string; finishedText: (person: P) => string; onOpen: (id: string) => void;
}) {
  const classes = useDialogClasses();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<Filter>('unfinished');
  const shown = useMemo(() => {
    const words = search.trim().toLowerCase();
    const rank = (p: P) => (waitsForMe(p) ? 0 : p.status === 'late' ? 1 : 2);
    return people
      .filter(p => FILTERS.find(f => f.id === filter)!.has(p) && (!words || [p.full_name, p.department_name].some(text => text?.toLowerCase().includes(words))))
      .sort((a, b) => rank(a) - rank(b) || dayOf(a).localeCompare(dayOf(b)));
  }, [people, search, filter, dayOf]);

  if (people.length === 0) return <EmptyState icon={icon} {...empty} />;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <div className="relative w-full sm:w-64">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Name or department" aria-label="Search the checklists" className="pl-8" />
        </div>
        <Select value={filter} onValueChange={v => setFilter(v as Filter)}>
          <SelectTrigger className="w-full sm:w-56" aria-label="Which ones"><SelectValue /></SelectTrigger>
          <SelectContent className={classes.menu}>
            {FILTERS.map(f => (
              <SelectItem key={f.id} value={f.id} className={`cursor-pointer ${classes.option}`}>{f.label} ({people.filter(f.has).length})</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      {shown.length === 0 ? (
        <EmptyState icon={icon} title="Nobody here" text={filter === 'unfinished' && !search ? 'Everyone has finished.' : 'Try another choice.'} />
      ) : (
        <Card className="divide-y divide-[hsl(var(--border))]">
          {shown.map(p => {
            const state = ONBOARDING_STATES[p.status];
            const next = p.steps.find(s => !s.done_at);
            const waiting = waitsForMe(p);
            return (
              <div key={p.staff_id} className="p-4 flex flex-wrap items-center gap-x-4 gap-y-3">
                <div className="flex-1 min-w-[200px]">
                  <p className="font-medium break-words">{p.full_name}</p>
                  <p className="text-sm text-muted-foreground break-words">
                    {[p.job_title, p.department_name ?? 'No department', severalBodies && (p.body_name ?? 'All bodies')].filter(Boolean).join(' · ')}
                  </p>
                  <p className="text-sm text-muted-foreground">{when(p)}</p>
                </div>
                <div className="w-full sm:w-80 space-y-1.5">
                  <div className="flex flex-wrap gap-1.5">
                    <ToneBadge tone={state.tone}>{state.label}</ToneBadge>
                    {waiting > 0 && <ToneBadge tone="amber">{waiting === 1 ? '1 step for you' : `${waiting} steps for you`}</ToneBadge>}
                  </div>
                  <Progress steps={p.steps} />
                  <p className="text-sm text-muted-foreground break-words">{next ? `Next: ${next.title}` : finishedText(p)}</p>
                </div>
                <Button variant={waiting ? 'default' : 'outline'} size="sm" onClick={() => onOpen(p.staff_id)} aria-label={`Open the checklist of ${p.full_name}`}>Open</Button>
              </div>
            );
          })}
        </Card>
      )}
    </div>
  );
}
