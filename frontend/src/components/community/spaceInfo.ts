import { EyeOff, Globe, Lock, type LucideIcon } from 'lucide-react';
import type { Partner, SpaceColour, SpaceJoining, SpaceRole, SpaceVisibility } from '../../services/communitySpaceService';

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

/** What a visibility means. above: what it is in or who runs it, whose admins count too. */
export const whoSees = (visibility: SpaceVisibility, above?: string) =>
  !above || visibility === 'public' ? VISIBILITIES[visibility].hint
    : visibility === 'listed' ? `Everyone sees that it exists. Only its members and the admins of ${above} see the discussions, events and resources.`
      : `Only its members and the VOCHE Team know that it exists. The admins of ${above} can't see it.`;

const list = new Intl.ListFormat('en-GB', { type: 'conjunction' });

/** "One Health Committee and Infectious Disease Alliance" */
export const namesAbove = (...names: (string | null | undefined)[]) => list.format(names.filter((name): name is string => !!name));

/** Whose admins can also do there what an owner can: of what it is in, or of the communities that run it together */
export const aboveOf = (space: { parent_name?: string | null; top_name?: string | null; partners: Partner[] }) =>
  namesAbove(space.parent_name, space.top_name, ...space.partners.map(partner => partner.name));

/** card: on the card of a community, for people who are not in it */
export const JOINING: Record<SpaceJoining, { label: string; hint: string; card: string }> = {
  open: { label: 'Open', hint: 'Anyone can join at once.', card: 'Anyone can join' },
  request: { label: 'On request', hint: 'People ask, and an admin accepts them.', card: 'Ask to join' },
  invite: { label: 'By invitation', hint: 'People need an invitation link from an admin.', card: 'By invitation' },
};

/** What to call it in a sentence */
export const kindOf = (space: { parent_slug?: string | null; is_group?: boolean; is_joint?: boolean }) =>
  space.is_joint ? 'joint space' : space.is_group ? 'working group' : space.parent_slug ? 'committee' : 'community';

/** "30 January 2027". A day without a time gets T00:00, so that it is the same day everywhere */
export const dayText = (moment: string) => new Date(moment).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' });

/** Where a working group stands: "Finished on 30 January 2027", "Until 30 January 2027" */
export const progressOf = (space: { due_on?: string | null; finished_at?: string | null }) =>
  space.finished_at ? `Finished on ${dayText(space.finished_at)}`
    : space.due_on ? `Until ${dayText(`${space.due_on}T00:00`)}` : null;

/** Today where the reader is: YYYY-MM-DD */
export const today = () => new Date().toLocaleDateString('en-CA');

/** "1 member", "12 members" */
export const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`;
