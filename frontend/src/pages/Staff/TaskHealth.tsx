import { useState } from 'react';
import { AlertTriangle, CircleCheck, ListChecks, OctagonPause, Search } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import type { DashboardPerson } from '../../services/staffService';
import { EmptyState } from '../Admin/AdminParts';
import { useDialogClasses } from '../Admin/adminUtils';

const COUNTS = ['on_track', 'blocked', 'late', 'to_confirm', 'confirmed'] as const;
type Counts = Record<(typeof COUNTS)[number], number>;

// The colours stay apart for colour-blind people too, and the numbers are always written next to the bar
const OPEN = [
  { id: 'on_track', label: 'on track', icon: CircleCheck, light: '#0066CC', dark: '#5CB8FF' },
  { id: 'blocked', label: 'blocked', icon: OctagonPause, light: '#F59E0B', dark: '#FBBF24' },
  { id: 'late', label: 'late', icon: AlertTriangle, light: '#C81E1E', dark: '#F2555A' },
] as const;

const openOf = (c: Counts) => c.on_track + c.blocked + c.late;
const allOf = (c: Counts) => openOf(c) + c.to_confirm + c.confirmed;
export const addUp = (people: DashboardPerson[]) =>
  Object.fromEntries(COUNTS.map(name => [name, people.reduce((sum, p) => sum + p[name], 0)])) as Counts;

interface Row extends Counts { id: string; name: string; about: string }
const worstFirst = (a: Row, b: Row) => b.late - a.late || b.blocked - a.blocked || a.name.localeCompare(b.name);
const count = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`;

/** How the deliverables and the tasks from leads and HR are going, by department or by person. */
export default function TaskHealth({ people, severalBodies, onOpenPerson }: {
  people: DashboardPerson[]; severalBodies: boolean; onOpenPerson: (staffId: string) => void;
}) {
  const { isDark } = useDialogClasses();
  const [by, setBy] = useState<'department' | 'person'>('department');
  const [search, setSearch] = useState('');
  const [department, setDepartment] = useState<{ key: string; name: string } | null>(null);
  // Those who are not in a department stay together per body
  const keyOf = (p: DashboardPerson) => p.department_id ?? `none-${p.org_id ?? ''}`;

  const departments: Row[] = [...new Set(people.map(keyOf))].map(key => {
    const theirs = people.filter(p => keyOf(p) === key);
    const body = severalBodies && (theirs[0].body_name ?? 'All bodies');
    return {
      ...addUp(theirs), id: key, name: theirs[0].department_name ?? 'No department',
      about: [body, count(theirs.length, 'person', 'people')].filter(Boolean).join(' · '),
    };
  });
  const words = search.trim().toLowerCase();
  const persons: Row[] = people
    .filter(p => (!department || keyOf(p) === department.key) && (!words || p.full_name.toLowerCase().includes(words)))
    .map(p => ({
      ...addUp([p]), id: p.staff_id, name: p.full_name,
      about: [p.job_title, p.department_name ?? 'No department', severalBodies && (p.body_name ?? 'All bodies')].filter(Boolean).join(' · '),
    }));
  const all = by === 'department' ? departments : persons;
  const rows = all.filter(r => allOf(r) > 0).sort(worstFirst);
  const without = all.length - rows.length;
  const longest = Math.max(1, ...rows.map(openOf));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex gap-1 rounded-xl border border-[hsl(var(--border))] p-1" role="group" aria-label="Show the tasks by">
          {(['department', 'person'] as const).map(b => (
            <button
              key={b} type="button" aria-pressed={by === b} onClick={() => { setBy(b); setDepartment(null); setSearch(''); }}
              className={`rounded-lg px-3 py-1.5 min-h-10 md:min-h-0 text-sm font-medium cursor-pointer transition-colors ${
                by === b ? 'bg-primary-color/10 text-primary-color' : 'text-muted-foreground hover:text-foreground'}`}
            >
              By {b}
            </button>
          ))}
        </div>
        {by === 'person' && (
          <div className="relative w-full sm:w-56">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
            <Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Name" aria-label="Search people" className="pl-8" />
          </div>
        )}
        {department && (
          <p className="text-sm flex flex-wrap items-center gap-2">
            Only {department.name} <Button variant="outline" size="sm" onClick={() => setDepartment(null)}>Show everyone</Button>
          </p>
        )}
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground sm:ml-auto" aria-label="Colours">
          {OPEN.map(({ id, label, icon: Icon, light, dark }) => (
            <li key={id} className="flex items-center gap-1.5">
              <Icon size={14} style={{ color: isDark ? dark : light }} aria-hidden /> {label[0].toUpperCase() + label.slice(1)}
            </li>
          ))}
        </ul>
      </div>

      {rows.length === 0 ? (
        <EmptyState
          icon={<ListChecks size={22} />} title="No deliverables or tasks yet"
          text={words ? 'Try another name.' : 'Deliverables come here once HR has approved an agreement.'}
        />
      ) : (
        <Card className="divide-y divide-[hsl(var(--border))]">
          {rows.map(r => (
            <div key={r.id} className="p-4 flex flex-wrap items-center gap-x-4 gap-y-2">
              <div className="flex-1 md:flex-none md:w-64 min-w-0">
                <p className="font-medium break-words">{r.name}</p>
                <p className="text-sm text-muted-foreground break-words">{r.about}</p>
              </div>
              <div className="order-last md:order-none w-full md:w-auto md:flex-1 space-y-1.5">
                {openOf(r) > 0 && (
                  <div className="flex gap-0.5 h-2.5" style={{ width: `${(openOf(r) / longest) * 100}%`, minWidth: 24 }} aria-hidden>
                    {OPEN.filter(o => r[o.id] > 0).map(o => (
                      <span
                        key={o.id} className="first:rounded-l last:rounded-r"
                        style={{ flexGrow: r[o.id], flexBasis: 0, minWidth: 6, background: isDark ? o.dark : o.light }}
                      />
                    ))}
                  </div>
                )}
                <p className="text-sm">
                  {openOf(r) > 0 ? OPEN.filter(o => r[o.id] > 0).map(o => `${r[o.id]} ${o.label}`).join(' · ') : 'Nothing open'}
                </p>
                {r.to_confirm + r.confirmed > 0 && (
                  <p className="text-sm text-muted-foreground">
                    {[r.to_confirm > 0 && `${r.to_confirm} waiting to be confirmed`, r.confirmed > 0 && `${r.confirmed} confirmed`].filter(Boolean).join(' · ')}
                  </p>
                )}
              </div>
              <Button
                variant="outline" size="sm"
                onClick={() => (by === 'department' ? (setBy('person'), setDepartment({ key: r.id, name: r.name })) : onOpenPerson(r.id))}
                aria-label={by === 'department' ? `The people of ${r.name}, ${r.about}` : `The tasks of ${r.name}`}
              >
                {by === 'department' ? 'People' : 'Tasks'}
              </Button>
            </div>
          ))}
        </Card>
      )}
      {rows.length > 0 && without > 0 && !words && (
        <p className="text-sm text-muted-foreground">
          {by === 'department'
            ? `${count(without, 'department has', 'departments have')} no deliverables or tasks yet.`
            : `${count(without, 'person has', 'people have')} no deliverables or tasks yet.`}
        </p>
      )}
    </div>
  );
}
