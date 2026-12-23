import type { ContractType, LoginState, StaffBody, StaffMe, StaffRole } from '../../services/staffService';
import { formatDate, type Tone } from '../Admin/adminUtils';

export const STAFF_KEY = ['staff'];

export const ROLES: Record<StaffRole, { label: string; does: string; tone: Tone }> = {
  superadmin: { label: 'Superadmin', does: 'The IT department. Adds people, sets their role, makes codes, and edits every body and its departments.', tone: 'red' },
  hr: { label: 'HR', does: 'Sees the people of every body with their contract, runs the departments, and makes new codes for admins, editors and viewers.', tone: 'amber' },
  admin: { label: 'Admin', does: 'Edits their body, and sees its people with their email address and last visit.', tone: 'blue' },
  editor: { label: 'Editor', does: "Edits their body's details.", tone: 'green' },
  viewer: { label: 'Viewer', does: 'Looks at their body, without changing anything.', tone: 'gray' },
};

export const ALL_BODIES_ROLES: StaffRole[] = ['superadmin', 'hr'];
export const BODY_ROLES: StaffRole[] = ['admin', 'editor', 'viewer'];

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

/** A day without a time, so it stays the same day in every time zone. */
export const dayText = (day?: string | null) =>
  day && formatDate(`${day}T00:00`, false);

/** The rules are checked by the server (staff_login_service.py). */
export const PASSWORD = { min: 4, max: 8, rule: '4 to 8 characters: letters, numbers or symbols, without spaces.' };

export const shortName = (body: Pick<StaffBody, 'name' | 'short_name'>) => body.short_name || body.name;

/** What the page header says about me: "Superadmin", "Editor at GHFC"... */
export function myRoleText(me: StaffMe): string {
  if (me.superadmin) return 'Superadmin';
  if (me.hr) return 'HR, all bodies';
  return me.bodies.filter(b => b.my_role).map(b => `${ROLES[b.my_role!].label} at ${shortName(b)}`).join(', ');
}
