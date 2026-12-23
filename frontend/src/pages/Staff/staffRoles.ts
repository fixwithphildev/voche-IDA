import type { StaffBody, StaffMe, StaffRole } from '../../services/staffService';
import type { Tone } from '../Admin/adminUtils';

export const STAFF_KEY = ['staff'];

export const ROLES: Record<StaffRole, { label: string; does: string; tone: Tone }> = {
  superadmin: { label: 'Superadmin', does: 'The IT department. Adds people, sets their role and edits every body.', tone: 'red' },
  hr: { label: 'HR', does: 'Sees the people of every body.', tone: 'amber' },
  admin: { label: 'Admin', does: 'Edits their body, and sees its people with their email address and last visit.', tone: 'blue' },
  editor: { label: 'Editor', does: "Edits their body's details.", tone: 'green' },
  viewer: { label: 'Viewer', does: 'Looks at their body, without changing anything.', tone: 'gray' },
};

export const ALL_BODIES_ROLES: StaffRole[] = ['superadmin', 'hr'];
export const BODY_ROLES: StaffRole[] = ['admin', 'editor', 'viewer'];

export const shortName = (body: Pick<StaffBody, 'name' | 'short_name'>) => body.short_name || body.name;

/** What the page header says about me: "Superadmin", "Editor at GHFC"... */
export function myRoleText(me: StaffMe): string {
  if (me.superadmin) return 'Superadmin';
  if (me.hr) return 'HR, all bodies';
  return me.bodies.filter(b => b.my_role).map(b => `${ROLES[b.my_role!].label} at ${shortName(b)}`).join(', ');
}
