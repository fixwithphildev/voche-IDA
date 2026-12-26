import { CircleCheck, LifeBuoy, TriangleAlert, type LucideIcon } from 'lucide-react';
import type { ProjectHealth, ProjectRow, ProjectStage } from '../../services/staffService';
import type { Tone } from '../Admin/adminUtils';
import { daysLeft } from './staffRoles';

export const PROJECT_STAGES: Record<ProjectStage, { label: string; tone: Tone; hint: string }> = {
  planned: { label: 'Not started', tone: 'gray', hint: 'It is planned, and nobody works on it yet.' },
  running: { label: 'Running', tone: 'blue', hint: 'People work on it.' },
  on_hold: { label: 'On hold', tone: 'gray', hint: 'It waits, and goes on later.' },
  finished: { label: 'Finished', tone: 'green', hint: 'It is done.' },
  stopped: { label: 'Stopped', tone: 'gray', hint: "It ended before it was done, and doesn't go on." },
};
export const ALL_PROJECT_STAGES = Object.keys(PROJECT_STAGES) as ProjectStage[];

/** Never only a colour: not everyone can tell red from green. */
export const HEALTH: Record<ProjectHealth, { label: string; tone: Tone; icon: LucideIcon }> = {
  green: { label: 'On track', tone: 'green', icon: CircleCheck },
  amber: { label: 'Needs attention', tone: 'amber', icon: TriangleAlert },
  red: { label: 'Needs help', tone: 'red', icon: LifeBuoy },
};
export const ALL_HEALTH = Object.keys(HEALTH) as ProjectHealth[];

export const isOver = (stage: ProjectStage) => stage === 'finished' || stage === 'stopped';
export const leadsOf = (p: Pick<ProjectRow, 'people'>) => p.people.filter(person => person.leads);

/** "In 12 days". Only until it is over. */
export const projectDeadline = (p: ProjectRow) => p.deadline && !isOver(p.stage) ? daysLeft(p.deadline) : null;

/** The parts of the list, what needs someone first. The first one that fits counts. */
const GROUPS: { id: string; title: string; closed?: boolean; has: (p: ProjectRow) => boolean }[] = [
  { id: 'over', title: 'Finished and stopped', closed: true, has: p => isOver(p.stage) },
  { id: 'red', title: HEALTH.red.label, has: p => p.health === 'red' },
  { id: 'amber', title: HEALTH.amber.label, has: p => p.health === 'amber' },
  { id: 'passed', title: 'The deadline has passed', has: p => p.passed },
  { id: 'running', title: HEALTH.green.label, has: p => p.stage === 'running' },
  { id: 'planned', title: PROJECT_STAGES.planned.label, has: p => p.stage === 'planned' },
  { id: 'on_hold', title: PROJECT_STAGES.on_hold.label, has: () => true },
];
export const inGroups = (projects: ProjectRow[]) => ['red', 'amber', 'passed', 'running', 'planned', 'on_hold', 'over']
  .map(id => ({ ...GROUPS.find(g => g.id === id)!, list: projects.filter(p => GROUPS.find(g => g.has(p))!.id === id) }))
  .filter(g => g.list.length > 0);
