import { EyeOff, Globe, Lock, type LucideIcon } from 'lucide-react';
import type { SpaceColour, SpaceJoining, SpaceRole, SpaceVisibility } from '../../services/communitySpaceService';

/** The colour an admin can choose for their community. White text can be read on each of them. */
export const COLOURS: Record<SpaceColour, { label: string; background: string }> = {
  blue: { label: 'Blue', background: 'bg-[#0066CC]' },
  teal: { label: 'Teal', background: 'bg-[#0B7A73]' },
  purple: { label: 'Purple', background: 'bg-[#6332B5]' },
  coral: { label: 'Coral', background: 'bg-[#C2410C]' },
  green: { label: 'Green', background: 'bg-[#15803D]' },
  ink: { label: 'Dark blue', background: 'bg-[#1F2340]' },
};

export const ROLES: Record<SpaceRole, { label: string; can: string }> = {
  guest: { label: 'Guest', can: 'reads' },
  member: { label: 'Member', can: 'reads, writes and replies' },
  moderator: { label: 'Moderator', can: 'also approves posts, events and resources, writes announcements and deletes' },
  admin: { label: 'Admin', can: 'also decides who enters, and changes the settings' },
  owner: { label: 'Owner', can: 'also chooses the admins' },
};

export const VISIBILITIES: Record<SpaceVisibility, { label: string; hint: string; icon: LucideIcon }> = {
  public: { label: 'Public', hint: 'Anyone can read it. Only members write.', icon: Globe },
  listed: { label: 'Members only', hint: 'Everyone sees that it exists. Only members see the discussions, events and resources.', icon: Lock },
  hidden: { label: 'Hidden', hint: 'Only its members and the VOCHE Team know that it exists.', icon: EyeOff },
};

/** What a visibility means. In a committee, the admins of the community it is in count too. */
export const whoSees = (visibility: SpaceVisibility, parentName?: string | null) =>
  !parentName || visibility === 'public' ? VISIBILITIES[visibility].hint
    : visibility === 'listed' ? `Everyone sees that it exists. Only its members and the admins of ${parentName} see the discussions, events and resources.`
      : `Only its members and the VOCHE Team know that it exists. The admins of ${parentName} can't see it.`;

export const JOINING: Record<SpaceJoining, { label: string; hint: string }> = {
  open: { label: 'Open', hint: 'Anyone can join at once.' },
  request: { label: 'On request', hint: 'People ask, and an admin accepts them.' },
  invite: { label: 'By invitation', hint: 'People need an invitation link from an admin.' },
};

/** What to call it in a sentence */
export const kindOf = (space: { parent_slug?: string | null }) => (space.parent_slug ? 'committee' : 'community');

/** "1 member", "12 members" */
export const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`;
