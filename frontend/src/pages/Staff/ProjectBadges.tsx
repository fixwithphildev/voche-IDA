import type { ProjectHealth, ProjectStage } from '../../services/staffService';
import { ToneBadge } from '../Admin/AdminParts';
import { HEALTH, isOver, PROJECT_STAGES } from './projectStates';

/** How far a project is, and how it goes. Before and after it runs, "On track" says nothing. */
export default function ProjectBadges({ stage, health }: { stage: ProjectStage; health: ProjectHealth }) {
  const { label, tone, icon: Icon } = HEALTH[health];
  return (
    <span className="flex flex-wrap gap-1.5">
      {!isOver(stage) && (stage === 'running' || health !== 'green') && <ToneBadge tone={tone}><Icon size={13} aria-hidden /> {label}</ToneBadge>}
      {stage !== 'running' && <ToneBadge tone={PROJECT_STAGES[stage].tone}>{PROJECT_STAGES[stage].label}</ToneBadge>}
    </span>
  );
}
