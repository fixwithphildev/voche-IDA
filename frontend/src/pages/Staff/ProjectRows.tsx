import { Card } from '../../components/ui/card';
import type { ProjectRow } from '../../services/staffService';
import { ToneBadge } from '../Admin/AdminParts';
import { formatDate } from '../Admin/adminUtils';
import ProjectBadges from './ProjectBadges';
import { leadsOf, projectDeadline } from './projectStates';
import { dayText } from './staffRoles';

/** Projects below each other, in the list and on the dashboard. */
export default function ProjectRows({ projects, severalBodies, onOpen }: { projects: ProjectRow[]; severalBodies: boolean; onOpen: (id: string) => void }) {
  return (
    <Card className="p-0 gap-0 overflow-hidden">
      <ul className="divide-y divide-[hsl(var(--border))]">
        {projects.map(p => <li key={p.id}><Row project={p} severalBodies={severalBodies} onOpen={() => onOpen(p.id)} /></li>)}
      </ul>
    </Card>
  );
}

/** The whole row opens the project. */
function Row({ project: p, severalBodies, onOpen }: { project: ProjectRow; severalBodies: boolean; onOpen: () => void }) {
  const [news, leads] = [projectDeadline(p), leadsOf(p)];
  return (
    <div className="relative p-4 grid gap-x-5 gap-y-2.5 md:grid-cols-[minmax(0,1fr)_11rem_9.5rem_9.5rem] md:items-start transition-colors hover:bg-muted/40">
      <div className="min-w-0 space-y-1.5">
        <button type="button" onClick={onOpen} className="block text-left font-semibold leading-snug break-words cursor-pointer hover:text-primary-color after:absolute after:inset-0">{p.title}</button>
        <p className="text-sm text-muted-foreground break-words empty:hidden">{[severalBodies && (p.body_name ?? 'All bodies'), p.department_name].filter(Boolean).join(' · ')}</p>
        <div className="flex flex-wrap gap-1.5">
          <ProjectBadges stage={p.stage} health={p.health} />
          {p.waiting && <ToneBadge tone="blue">Waiting for you</ToneBadge>}
        </div>
        {p.update_text && <p className="text-sm break-words line-clamp-3">{p.update_text}</p>}
      </div>
      <p className="text-sm break-words">
        <span className="text-muted-foreground">Led by </span>
        {leads.map(person => person.full_name).join(', ') || <span className="text-destructive">nobody any more</span>}
      </p>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm md:flex-col md:items-start">
        <span>{p.deadline ? <><span className="text-muted-foreground md:sr-only">Deadline: </span><span className="font-medium">{dayText(p.deadline)}</span></> : <span className="text-muted-foreground">No deadline</span>}</span>
        {news && <ToneBadge tone={news.tone}>{news.text}</ToneBadge>}
      </div>
      <div className="text-sm space-y-1">
        {p.tasks > 0 && <p>{p.tasks_done} of {p.tasks} tasks done</p>}
        <p className={p.quiet ? 'text-destructive' : 'text-muted-foreground'}>{p.quiet ? 'No update since' : p.updated_at === p.created_at ? 'Added' : 'Updated'} {formatDate(p.updated_at, false)}</p>
      </div>
    </div>
  );
}
