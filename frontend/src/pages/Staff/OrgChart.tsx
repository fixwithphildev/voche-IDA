import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, ChevronDown, ChevronRight, Network } from 'lucide-react';
import { Card } from '../../components/ui/card';
import { staffService, type StaffEntry, type StaffMe } from '../../services/staffService';
import { EmptyState, LoadingCards } from '../Admin/AdminParts';
import EditDetails from './EditDetails';
import { Details, Initials } from './PersonDetails';
import PickOne from './PickOne';
import { shortName, STAFF_KEY } from './staffRoles';

interface Node { person: StaffEntry; team: Node[]; everyone: number }

/**
 * Who reports to whom, from the directory. Whoever has no lead here, or one who isn't on this chart, is at the top.
 * When people lead each other in a circle, one of them is at the top, so that nobody is left out.
 */
function chart(people: StaffEntry[]): { trees: Node[]; alone: StaffEntry[] } {
  const here = new Set(people.map(p => p.id));
  const teams = new Map<string, StaffEntry[]>();
  const top: StaffEntry[] = [];
  for (const p of [...people].sort((a, b) => a.full_name.localeCompare(b.full_name))) {
    if (p.lead_id && here.has(p.lead_id)) teams.set(p.lead_id, [...(teams.get(p.lead_id) ?? []), p]);
    else top.push(p);
  }
  const placed = new Set<string>();
  const grow = (person: StaffEntry): Node => {
    placed.add(person.id);
    const team = (teams.get(person.id) ?? []).flatMap(p => placed.has(p.id) ? [] : [grow(p)]);
    return { person, team, everyone: team.reduce((sum, n) => sum + 1 + n.everyone, 0) };
  };
  const trees = top.map(grow);
  for (const p of people) if (!placed.has(p.id)) trees.push(grow(p));
  return {
    trees: trees.filter(t => t.team.length > 0 || t.person.lead_id).sort((a, b) => b.everyone - a.everyone),
    alone: trees.filter(t => t.team.length === 0 && !t.person.lead_id).map(t => t.person),
  };
}

/** Everyone I see in the directory, under the person they report to. */
export default function OrgChart({ me }: { me: StaffMe }) {
  const [params, setParams] = useSearchParams();
  const [openId, setOpenId] = useState<string | null>(null);
  const [editing, setEditing] = useState<StaffEntry | null>(null);
  const directory = useQuery({ queryKey: [...STAFF_KEY, 'directory'], queryFn: staffService.directory });
  const departments = useQuery({ queryKey: [...STAFF_KEY, 'departments'], queryFn: staffService.departments });

  const body = me.bodies.find(b => b.org_id === params.get('body'))?.org_id ?? '';
  const { trees, alone } = useMemo(
    () => chart((directory.data ?? []).filter(p => !body || p.org_id === body)), [directory.data, body]);

  if (directory.isLoading) return <LoadingCards />;
  if (!directory.data) return <EmptyState icon={<AlertTriangle size={22} />} title="Could not load the chart" text="Check your connection and try again." />;

  const open = directory.data.find(p => p.id === openId) ?? null;
  const severalBodies = me.bodies.length > 1;
  return (
    <section className="space-y-6">
      {severalBodies && (
        <div className="w-full sm:w-64">
          <PickOne
            id="chart-body" label="Body" none="All bodies" value={body}
            onChange={v => setParams({ tab: 'directory', show: 'chart', ...(v && { body: v }) }, { replace: true })}
            options={me.bodies.map(b => ({ id: b.org_id, name: shortName(b) }))}
          />
        </div>
      )}

      {trees.length === 0 ? (
        <EmptyState
          icon={<Network size={22} />} title="Nobody has a lead yet"
          text="The chart draws itself. HR chooses the lead of each department, or of one person, and puts people in their department."
        />
      ) : (
        <Card className="p-4 sm:p-5">
          <ul className="space-y-3">
            {trees.map(t => <Branch key={t.person.id} node={t} severalBodies={severalBodies && !body} isTop onOpen={setOpenId} />)}
          </ul>
        </Card>
      )}

      {alone.length > 0 && (
        <div className="space-y-3">
          <h2 className="font-semibold">Without a lead ({alone.length})</h2>
          <p className="text-sm text-muted-foreground">
            They are in the chart once {me.can_manage_departments ? 'you put them in a department that has a lead, or choose who they report to.' : 'HR puts them in a department that has a lead, or chooses who they report to.'}
          </p>
          <ul className="flex flex-wrap gap-2">
            {alone.map(p => (
              <li key={p.id}>
                <button
                  type="button" onClick={() => setOpenId(p.id)}
                  className="rounded-full border border-[hsl(var(--border))] px-3 py-1.5 min-h-10 md:min-h-0 text-sm cursor-pointer transition-colors hover:border-primary-color/50 hover:text-primary-color"
                >
                  {p.full_name}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {open && <Details person={open} onEdit={() => { setOpenId(null); setEditing(open); }} onClose={() => setOpenId(null)} />}
      {editing && <EditDetails key={editing.id} person={editing} me={me} departments={departments.data ?? []} onClose={() => setEditing(null)} />}
    </section>
  );
}

function Branch({ node, severalBodies, isTop = false, onOpen }: {
  node: Node; severalBodies: boolean; isTop?: boolean; onOpen: (id: string) => void;
}) {
  const [shown, setShown] = useState(true);
  const { person: p, team, everyone } = node;
  const where = [p.department_name, severalBodies && (p.body_name ?? 'All bodies'), p.location].filter(Boolean).join(' · ');
  return (
    <li>
      <div className="flex items-start gap-2 py-1.5">
        {team.length > 0 ? (
          <button
            type="button" onClick={() => setShown(!shown)} aria-expanded={shown} aria-label={`The team of ${p.full_name}`}
            className="shrink-0 w-8 h-10 flex items-center justify-center rounded-md text-muted-foreground cursor-pointer hover:bg-muted/60 hover:text-foreground"
          >
            {shown ? <ChevronDown size={16} aria-hidden /> : <ChevronRight size={16} aria-hidden />}
          </button>
        ) : <span className="shrink-0 w-8" aria-hidden />}
        <Initials name={p.full_name} />
        <div className="min-w-0">
          <p className="leading-snug break-words">
            <button type="button" onClick={() => onOpen(p.id)} className="font-medium text-left cursor-pointer hover:text-primary-color hover:underline">{p.full_name}</button>
            {p.is_me && <span className="text-muted-foreground"> (you)</span>}
            {everyone > 0 && <span className="text-sm text-muted-foreground"> · {everyone} {everyone === 1 ? 'person' : 'people'}</span>}
          </p>
          <p className="text-sm text-muted-foreground break-words">{p.job_title || 'No job title yet'}{where && ` · ${where}`}</p>
          {isTop && p.lead_name && <p className="text-sm text-muted-foreground break-words">Reports to {p.lead_name}</p>}
        </div>
      </div>
      {team.length > 0 && shown && (
        <ul className="ml-4 border-l border-[hsl(var(--border))] pl-1 sm:pl-4">
          {team.map(n => <Branch key={n.person.id} node={n} severalBodies={severalBodies} onOpen={onOpen} />)}
        </ul>
      )}
    </li>
  );
}
