import {
  BookOpen, Building2, Calendar, CalendarDays, ClipboardList, Contact, FlaskConical, Handshake, Home, MessageCircle,
  Newspaper, Shapes, ShieldAlert, Signpost, User as UserIcon, Users, type LucideIcon,
} from 'lucide-react';
import type { User } from '../../types/db';
import { dashboardPathFor } from '../../utils/dashboard';
import { isAdmin, isSecurity } from '../../utils/userTypes';

/**
 * Every menu of the site is made from these lists: the top bar, the phone menu, the account menu and the footer.
 * A page has one place only, so add it here once. Messages and notifications are the two icons in the top bar.
 */
export interface MenuLink {
  path: string;
  label: string;
  icon: LucideIcon;
  /** What it is for, in the small lists that open from the top bar. */
  text?: string;
  /** Addresses that belong to it too, but don't begin with its own. */
  also?: string;
}

export interface MenuGroup {
  label: string;
  links: MenuLink[];
}

export const SITE_MENU: (MenuLink | MenuGroup)[] = [
  { path: '/', label: 'Home', icon: Home },
  { path: '/trials', label: 'Trials', icon: FlaskConical },
  {
    label: 'Learn',
    links: [
      { path: '/topics', label: 'Topics', icon: Shapes, text: 'One page for each condition' },
      { path: '/guides', label: 'Guides', icon: Signpost, text: 'What to know before you join a trial' },
      { path: '/resources', label: 'Resources', icon: BookOpen, text: 'Toolkits, reports and videos' },
      { path: '/assistant', label: 'VOCHE Assistant', icon: MessageCircle, text: 'Ask a question' },
    ],
  },
  {
    label: 'Community',
    links: [
      { path: '/community', label: 'Communities', icon: Users, text: 'Find yours and join the discussions', also: '/communities' },
      { path: '/news', label: 'News', icon: Newspaper, text: 'What communities share with everyone' },
      { path: '/directory', label: 'People directory', icon: Contact, text: 'Find other members' },
    ],
  },
  { path: '/events', label: 'Events', icon: Calendar },
  { path: '/requests', label: 'Requests', icon: Handshake },
];

export const isGroup = (entry: MenuLink | MenuGroup): entry is MenuGroup => 'links' in entry;

const begins = (pathname: string, path: string) => pathname === path || pathname.startsWith(`${path}/`);

/** Is this page, or a page under it, open now? */
export function isHere({ path, also }: MenuLink, pathname: string): boolean {
  if (path === '/') return pathname === '/';
  return begins(pathname, path) || (!!also && begins(pathname, also));
}

/** What belongs to the person: their own pages, and the places where they work. */
export function accountLinks(user: User, hasStaffLogin: boolean): { mine: MenuLink[]; work: MenuLink[] } {
  return {
    mine: [
      { path: dashboardPathFor(user.user_type), label: 'My profile', icon: UserIcon },
      { path: '/calendar', label: 'My calendar', icon: CalendarDays },
      { path: '/surveys', label: 'Surveys', icon: ClipboardList },
    ],
    work: [
      ...(isSecurity(user) ? [{ path: '/admin', label: 'Admin portal', icon: ShieldAlert }] : []),
      ...(isAdmin(user) || hasStaffLogin ? [{ path: '/staff', label: 'Staff area', icon: Building2 }] : []),
    ],
  };
}

/** The two work places have a side menu of their own, so the top bar leaves the site's menu out there. */
export function workPlaceOf(pathname: string): string | null {
  if (pathname === '/staff') return 'Staff area';
  if (pathname === '/admin') return 'Admin portal';
  return null;
}
