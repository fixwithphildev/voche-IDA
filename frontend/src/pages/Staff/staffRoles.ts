import type {
  AgreementRow, AgreementStatus, BoardPlace, CheckinEvery, ContractType, LearningType, LeavingReason, LoginState, NewsAudience, OnboardingStatus, StaffBody, StaffMe, StaffPerson, StaffRole, StaffTask,
  StepTickedBy, TaskStatus,
} from '../../services/staffService';
import { formatDate, type Tone } from '../Admin/adminUtils';

export const STAFF_KEY = ['staff'];

/** The board room, whatever someone's role is. Said when it isn't 'no'. */
export const BOARD_PLACES: Record<Exclude<BoardPlace, 'no'>, string> = { reads: 'On the board', keeps: 'On the board, keeps the papers' };

export const ROLES: Record<StaffRole, { label: string; does: string; tone: Tone }> = {
  superadmin: { label: 'Superadmin', does: 'The IT department. Adds people, sets their role, makes codes, and edits every body and its departments.', tone: 'red' },
  hr: { label: 'HR', does: 'Sees the people of every body with their contract, approves their agreements, confirms their tasks, opens the dashboard, runs the departments, posts news, runs polls and adds to the calendar and the links for everyone, keeps the handbook and the fundraising list of every body, brings in lists of staff, and makes new codes for admins, leads, editors and viewers.', tone: 'amber' },
  management: { label: 'Management', does: 'For the executive director. Sees everything HR sees, with the dashboard, can comment on tasks, posts news, runs polls and adds to the calendar and the links for everyone, and keeps the fundraising list of every body. Changes nothing else.', tone: 'amber' },
  admin: { label: 'Admin', does: 'Edits their body, posts its news, adds to its calendar and links, keeps its fundraising list, and sees its people with their email address and last visit.', tone: 'blue' },
  lead: { label: 'Lead', does: 'Leads a department or a project, and signs the agreements and confirms the tasks of the people who report to them. Posts news and adds to the calendar and the links for their body and department. Keeps the fundraising list of their body, and looks at the rest without changing it.', tone: 'blue' },
  editor: { label: 'Editor', does: "Edits their body's details, posts its news, adds to its calendar and links, and keeps its fundraising list.", tone: 'green' },
  viewer: { label: 'Viewer', does: 'Looks at their body without changing it. Can write meeting notes, and add calls to its fundraising list.', tone: 'gray' },
};

export const ALL_BODIES_ROLES: StaffRole[] = ['superadmin', 'hr', 'management'];
export const BODY_ROLES: StaffRole[] = ['admin', 'lead', 'editor', 'viewer'];

/** The choices for a lead: those with the Lead role first, and marked. Someone with another role can lead too. */
export const leadChoices = (people: StaffPerson[]) =>
  [...people].sort((a, b) => Number(b.role === 'lead') - Number(a.role === 'lead'))
    .map(p => ({ id: p.id, name: p.role === 'lead' ? `${p.full_name} (Lead)` : p.full_name }));

/** Instead of the last visit, while someone can't sign in with a password of their own. */
export const LOGIN_STATES: Record<Exclude<LoginState, 'ready'>, string> = {
  no_code: 'Needs a code',
  code_waiting: 'Code not used yet',
  code_expired: 'Code has expired',
  blocked: 'Blocked, needs a new code',
};

export const CONTRACT_TYPES: Record<ContractType, string> = {
  staff: 'Staff', contributor: 'Contributor', intern: 'Intern', volunteer: 'Volunteer', consultant: 'Consultant',
};

export const AGREEMENT_STATES: Record<AgreementStatus, { label: string; tone: Tone }> = {
  not_started: { label: 'Not started', tone: 'gray' },
  draft: { label: 'Draft', tone: 'gray' },
  waiting_for_lead: { label: 'Waiting for lead', tone: 'amber' },
  changes_requested: { label: 'Changes requested', tone: 'red' },
  waiting_for_hr: { label: 'Waiting for HR', tone: 'blue' },
  approved: { label: 'Approved', tone: 'green' },
};

/** Who has to do something now, and since when. */
export function agreementNews(
  a: Pick<AgreementRow, 'status' | 'full_name' | 'lead_name' | 'hr_name' | 'hr_signed_at'> & Partial<Pick<AgreementRow, 'my_turn' | 'is_mine'>>,
): string {
  if (a.my_turn && !a.is_mine) return `Waiting for you to sign ${a.status === 'waiting_for_hr' ? 'as HR' : 'as the lead'}`;
  switch (a.status) {
    case 'not_started': return a.is_mine ? 'Write it together with your lead. It takes about 10 minutes.' : 'Has not started yet';
    case 'draft': return a.is_mine ? 'Not signed yet. Only you can read it.' : 'Is still writing';
    case 'changes_requested': return a.is_mine ? 'Edit your agreement and sign it again.' : `${a.full_name} is changing it`;
    case 'waiting_for_lead': return a.lead_name ? `Waiting for ${a.lead_name} (lead)` : 'There is no lead now. HR has to choose one in the staff directory.';
    case 'waiting_for_hr': return a.hr_name ? `Waiting for ${a.hr_name} (HR)` : 'Waiting for HR';
    case 'approved': return `Approved on ${formatDate(a.hr_signed_at, false)}`;
  }
}

export const LEARNING_TYPES: Record<LearningType, string> = { on_the_job: 'On the job', training: 'Training' };

/** A day without a time, so it stays the same day in every time zone. */
export const dayText = (day?: string | null) =>
  day && formatDate(`${day}T00:00`, false);

/** Today where I am, as YYYY-MM-DD. */
export const today = () => new Date().toLocaleDateString('en-CA');

/** Until a deadline: "In 12 days". */
export function daysLeft(day: string): { text: string; tone: Tone } {
  const days = Math.round((Date.parse(day) - Date.parse(today())) / 86_400_000);
  if (days < 0) return { text: days === -1 ? 'Yesterday' : `${-days} days ago`, tone: 'red' };
  const text = days === 0 ? 'Today' : days === 1 ? 'Tomorrow' : `In ${days} days`;
  return { text, tone: days <= 3 ? 'red' : days <= 14 ? 'amber' : 'gray' };
}

export const TASK_STATES: Record<TaskStatus, { label: string; tone: Tone }> = {
  not_started: { label: 'Not started', tone: 'gray' },
  in_progress: { label: 'In progress', tone: 'blue' },
  blocked: { label: 'Blocked', tone: 'red' },
  done: { label: 'Done', tone: 'green' },
  confirmed: { label: 'Confirmed', tone: 'green' },
};

/** Nobody confirms an action item, a task of a project, or one that someone wrote for themselves. */
export const isConfirmed = (t: StaffTask) => t.kind === 'deliverable' || t.kind === 'assigned';
export const waitsToBeConfirmed = (t: StaffTask) => t.status === 'done' && !t.finished;
export const isFinished = (t: StaffTask) => t.finished;
export const taskState = (t: StaffTask) => waitsToBeConfirmed(t) ? { label: 'Done, not confirmed yet', tone: 'amber' as Tone } : TASK_STATES[t.status];
export const taskFrom = (t: StaffTask) =>
  t.kind === 'deliverable' ? 'From the agreement'
  : t.kind === 'meeting' ? `From ${t.meeting_title ? `the meeting “${t.meeting_title}”` : 'a meeting'}`
  : t.kind === 'project' ? `From ${t.project_title ? `the project “${t.project_title}”` : 'a project'}`
  : t.kind === 'own' ? (t.is_mine ? 'Added by you' : 'Own task') : `Given by ${t.assigned_by_name ?? 'someone who left'}`;

export const ONBOARDING_STATES: Record<OnboardingStatus, { label: string; tone: Tone }> = {
  in_progress: { label: 'In progress', tone: 'blue' },
  late: { label: 'Late', tone: 'red' },
  finished: { label: 'Finished', tone: 'green' },
};

export const TICKED_BY: Record<StepTickedBy, string> = {
  person: 'The person', lead: 'Their lead', hr: 'HR',
  signed_in: 'VOCHE, once they have chosen a password',
  details: 'VOCHE, once their location, working days and skills are filled in',
  agreement: 'VOCHE, once their agreement is approved',
};

export const LEAVING_REASONS: Record<LeavingReason, string> = {
  contract_ended: 'My contract or project ends', new_job: 'A new job', studies: 'My studies', time: 'Not enough time',
  work: 'The work or the team', personal: 'Personal reasons', other: 'Something else',
};

/** "GHFC", "Policy", or "Policy at GHFC" for those who see several bodies. */
export const newsFor = (p: NewsAudience, severalBodies: boolean) =>
  !p.org_id ? 'everyone' : !p.department_id ? p.body_name : severalBodies ? `${p.department_name} at ${p.body_name}` : p.department_name;

/** The choices for whom something is, with the value of each. */
export const audienceKey = (a: NewsAudience) => a.department_id ?? a.org_id ?? 'everyone';
export const audienceChoices = (audiences: NewsAudience[]) => audiences.map(a => ({
  id: audienceKey(a),
  name: a.department_id ? `${a.body_name} · ${a.department_name}` : a.org_id ? `Everyone at ${a.body_name}` : 'Everyone, in every body',
}));
/** Who else sees it, besides those it is for. */
export const alsoSees = (a: NewsAudience) =>
  a.department_id ? `The admins and editors of ${a.body_name}, HR, management and the IT department can see it too.`
    : a.org_id ? 'HR, management and the IT department can see it too.' : undefined;

export const RATINGS = ['Bad', 'Not so good', 'Okay', 'Good', 'Very good'];

export const CHECKIN_EVERY: Record<CheckinEvery, string> = { two_weeks: 'Every 2 weeks', month: 'Every month, on the 1st' };

/** The rules are checked by the server (staff_login_service.py). */
export const PASSWORD = { min: 4, max: 8, rule: '4 to 8 characters: letters, numbers or symbols, without spaces.' };

export const shortName = (body: Pick<StaffBody, 'name' | 'short_name'>) => body.short_name || body.name;

/** What the page header says about me: "Superadmin", "Editor at GHFC"... */
export function myRoleText(me: StaffMe): string {
  if (me.superadmin) return 'Superadmin';
  if (me.hr) return 'HR, all bodies';
  if (me.management) return 'Management, all bodies';
  return me.bodies.filter(b => b.my_role).map(b => `${ROLES[b.my_role!].label} at ${shortName(b)}`).join(', ');
}
