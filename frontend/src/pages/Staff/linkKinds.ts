import { BookOpen, ChartNoAxesColumn, FolderOpen, GraduationCap, Hash, Link2, Palette, type LucideIcon } from 'lucide-react';
import type { LinkKind } from '../../services/staffService';

/** In the order of the page. */
export const LINK_KINDS: Record<LinkKind, { label: string; many: string; icon: LucideIcon; tone: string; hint: string }> = {
  policy: { label: 'Handbook or policy', many: 'Handbook and policies', icon: BookOpen, tone: 'trust-blue', hint: 'Only HR and the IT department can add and change these.' },
  course: { label: 'Course', many: 'Courses', icon: GraduationCap, tone: 'trust-teal', hint: 'It is under “Learning” too, where people say that they have finished it.' },
  report: { label: 'Strategy or report', many: 'Strategy and reports', icon: ChartNoAxesColumn, tone: 'trust-purple', hint: 'Such as the strategic plan or the annual report.' },
  template: { label: 'Template', many: 'Templates and brand kit', icon: Palette, tone: 'trust-coral', hint: 'Templates, logos and guidelines.' },
  drive: { label: 'Drive folder', many: 'Google Drive', icon: FolderOpen, tone: 'trust-amber', hint: 'Google Drive decides who can open it, so share the folder there with the same people.' },
  slack: { label: 'Slack channel', many: 'Slack', icon: Hash, tone: 'trust-teal', hint: 'In Slack, open the channel and copy its link. Slack decides who can open it.' },
  other: { label: 'Something else', many: 'Other links', icon: Link2, tone: 'trust-grey', hint: 'Such as a form or a tool.' },
};
export const ALL_LINK_KINDS = Object.keys(LINK_KINDS) as LinkKind[];

/** "drive.google.com", to see where it goes. */
export const hostOf = (link: string) => link.replace(/^https?:\/\/(www\.)?/i, '').split(/[/?#]/)[0];
