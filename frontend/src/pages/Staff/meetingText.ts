import type { MeetingValues, NewsAudience } from '../../services/staffService';
import { longDay } from '../../utils/days';

/** "Tuesday 12 January 2027" */
export const fullDay = (day: string) => `${longDay(day)} ${day.slice(0, 4)}`;

/** One on each line, also when someone began them with a dash or a number. */
export const points = (text?: string | null) =>
  (text ?? '').split('\n').map(line => line.replace(/^\s*([-*•–]|\d+[.)])\s+/, '').trim()).filter(Boolean);

export function whoReads(p: NewsAudience): string {
  if (!p.org_id) return 'Everyone in the staff area can read these notes.';
  const them = p.department_id ? `The people in ${p.department_name}, the admins and editors of ${p.body_name}` : `Everyone at ${p.body_name}`;
  return `${them}, HR, management and the IT department can read these notes.`;
}

export interface Draft {
  values: MeetingValues;
  /** Who reads them, for new ones that aren't on the calendar */
  place: string;
  /** Of the notes that are being changed */
  version?: number;
  /** Where to go on writing */
  where: Record<string, string>;
}
/** What someone was writing when they went to another tab. Only here, until they close the page or sign out. */
export const drafts = new Map<string, Draft>();
