import { apiClient } from '../lib/apiClient';
import { COMMUNITY_SPACES } from '../lib/api';
import type { MessageFile } from '../types/messaging';

/** Each role can do what the ones before it can. */
export type SpaceRole = 'guest' | 'member' | 'moderator' | 'admin' | 'owner';
export type SpaceVisibility = 'public' | 'listed' | 'hidden';
export type SpaceJoining = 'open' | 'request' | 'invite';
export type SpaceColour = 'blue' | 'teal' | 'purple' | 'coral' | 'green' | 'ink';
/** The parts of a community that its admins can switch off */
export type SpaceSection = 'discussions' | 'events' | 'resources' | 'members';

/** A community that runs a joint space. you_run_it: this person decides for that community */
export interface Partner { slug: string; name: string; short_name?: string | null; you_run_it: boolean }

/** A community with its own page, members and admins. A committee, board or team is one inside another community, and a
 * working group is a small one inside a community or a committee, to get one thing done. A joint space is run by several
 * communities together. */
export interface SpaceSummary {
  slug: string;
  name: string;
  short_name?: string | null;
  description?: string | null;
  colour: SpaceColour;
  logo?: string | null;
  visibility: SpaceVisibility;
  joining: SpaceJoining;
  member_count: number;
  post_count: number;
  my_role?: SpaceRole | null;
  my_status?: 'active' | 'requested' | 'removed' | null;
  /** What most people write in: ISO code, as es */
  language: string;
  sections_off: SpaceSection[];
  /** What a committee or a working group is in */
  parent_slug?: string | null;
  parent_name?: string | null;
  is_group: boolean;
  /** The target date of a working group: YYYY-MM-DD */
  due_on?: string | null;
  /** The work is done: it can only be read */
  finished_at?: string | null;
  is_joint: boolean;
  /** Only for a joint space: who runs it */
  partners: Partner[];
}

export interface Space extends SpaceSummary {
  community_id: string;
  /** A wide picture at the top of its page */
  banner?: string | null;
  rules?: string | null;
  /** Opened with a working invitation link */
  invited: boolean;
  can_read: boolean;
  can_write: boolean;
  can_moderate: boolean;
  can_manage: boolean;
  can_name_admins: boolean;
  waiting_requests: number;
  waiting_posts: number;
  /** Events and resources */
  waiting_items: number;
  /** What other communities want to show here */
  waiting_shares: number;
  /** Its members and moderators may share with other communities. Its admins always can */
  members_can_share: boolean;
  /** The committees and working groups in it that this person may know about */
  committee_count: number;
  group_count: number;
  /** The joint spaces it runs with others, and those it was asked to run too (only its admins read that number) */
  joint_count: number;
  waiting_joint: number;
  /** For the admins of a joint space: who still has to say yes or no */
  invited_partners: Partner[];
  /** For a working group in a committee: the community that the committee is in */
  top_name?: string | null;
  /** What came out of a finished working group */
  outcome?: string | null;
  /** The chat of a working group, for the people in it */
  chat_id?: string | null;
}

export interface SpaceMember {
  user_id: string;
  display_name: string;
  avatar?: string | null;
  role: SpaceRole;
  joined_at: string;
  is_verified_hcp: boolean;
}

export interface WaitingRequest {
  user_id: string;
  display_name: string;
  avatar?: string | null;
  note?: string | null;
  asked_at: string;
  is_verified_hcp: boolean;
}

export interface SpaceInvite { token: string; expires_at: string }

export interface NewCommittee {
  name: string;
  description: string;
  visibility: SpaceVisibility;
  joining: SpaceJoining;
}

/** Its description says what it should get done */
export interface NewGroup extends NewCommittee { due_on: string | null }

/** partners: the addresses of the communities to ask */
export interface NewJointSpace extends NewCommittee { partners: string[] }

/** To run a joint space too */
export interface JointInvitation {
  slug: string;
  name: string;
  description?: string | null;
  visibility: SpaceVisibility;
  run_by: string[];
  asked_at: string;
}

export interface CommitteeAddress { slug: string; name: string; is_group: boolean; is_joint: boolean }

export interface SpaceSettings {
  /** Its admins change the name of a committee, a working group or a joint space. Only a VOCHE admin changes the name of a community */
  name?: string;
  /** Only for a working group */
  due_on?: string | null;
  description: string;
  rules: string;
  colour: SpaceColour;
  visibility: SpaceVisibility;
  joining: SpaceJoining;
  members_can_share: boolean;
  sections_off: SpaceSection[];
  language: string;
}

/** A post that waits for a moderator, or a reply with files to one. */
export interface WaitingPost {
  post_id: string;
  /** Only for a reply */
  comment_id?: string | null;
  community_id: string;
  title: string;
  content: string;
  post_type: string;
  author_name?: string | null;
  created_at: string;
  was_edited: boolean;
  files: MessageFile[];
}

export const communitySpaceService = {
  list: async (): Promise<SpaceSummary[]> => (await apiClient.get(COMMUNITY_SPACES.LIST)).data,

  get: async (slug: string, invite?: string): Promise<Space> =>
    (await apiClient.get(COMMUNITY_SPACES.GET(slug), { params: { invite } })).data,

  join: async (slug: string, invite?: string, note?: string): Promise<{ status: 'active' | 'requested' }> =>
    (await apiClient.post(COMMUNITY_SPACES.JOIN(slug), { invite, note })).data,

  leave: async (slug: string): Promise<void> => { await apiClient.delete(COMMUNITY_SPACES.JOIN(slug)); },

  members: async (slug: string, params: { search?: string; page: number }): Promise<{ data: SpaceMember[]; meta: { total: number; page: number; pages: number } }> =>
    (await apiClient.get(COMMUNITY_SPACES.MEMBERS(slug), { params })).data,

  changeRole: async (slug: string, userId: string, role: SpaceRole): Promise<void> => {
    await apiClient.patch(COMMUNITY_SPACES.MEMBER(slug, userId), { role });
  },

  removeMember: async (slug: string, userId: string): Promise<void> => {
    await apiClient.delete(COMMUNITY_SPACES.MEMBER(slug, userId));
  },

  requests: async (slug: string): Promise<{ requests: WaitingRequest[]; invite: SpaceInvite | null }> =>
    (await apiClient.get(COMMUNITY_SPACES.REQUESTS(slug))).data,

  decideRequest: async (slug: string, userId: string, accept: boolean): Promise<void> => {
    await apiClient.post(COMMUNITY_SPACES.REQUEST(slug, userId), { accept });
  },

  newInvite: async (slug: string): Promise<SpaceInvite> => (await apiClient.post(COMMUNITY_SPACES.INVITE(slug))).data,

  stopInvite: async (slug: string): Promise<void> => { await apiClient.delete(COMMUNITY_SPACES.INVITE(slug)); },

  changeSettings: async (slug: string, settings: SpaceSettings): Promise<void> => {
    await apiClient.put(COMMUNITY_SPACES.GET(slug), settings);
  },

  createCommittee: async (slug: string, committee: NewCommittee): Promise<CommitteeAddress> =>
    (await apiClient.post(COMMUNITY_SPACES.COMMITTEES(slug), committee)).data,

  createGroup: async (slug: string, group: NewGroup): Promise<CommitteeAddress> =>
    (await apiClient.post(COMMUNITY_SPACES.GROUPS(slug), group)).data,

  finishGroup: async (slug: string, outcome: string): Promise<void> => { await apiClient.post(COMMUNITY_SPACES.FINISH(slug), { outcome }); },

  resumeGroup: async (slug: string): Promise<void> => { await apiClient.delete(COMMUNITY_SPACES.FINISH(slug)); },

  createJoint: async (slug: string, space: NewJointSpace): Promise<CommitteeAddress> =>
    (await apiClient.post(COMMUNITY_SPACES.JOINT(slug), space)).data,

  jointInvitations: async (slug: string): Promise<JointInvitation[]> => (await apiClient.get(COMMUNITY_SPACES.JOINT_INVITATIONS(slug))).data,

  answerJoint: async (slug: string, space: string, accept: boolean): Promise<void> => {
    await apiClient.post(`${COMMUNITY_SPACES.JOINT_INVITATIONS(slug)}/${space}`, { accept });
  },

  askPartner: async (space: string, slug: string): Promise<void> => { await apiClient.post(COMMUNITY_SPACES.PARTNERS(space), { slug }); },

  /** Takes an invitation back, or leaves with your own community */
  removePartner: async (space: string, slug: string): Promise<void> => { await apiClient.delete(`${COMMUNITY_SPACES.PARTNERS(space)}/${slug}`); },

  /** Closed committees, working groups and joint spaces */
  closedCommittees: async (slug: string): Promise<CommitteeAddress[]> => (await apiClient.get(COMMUNITY_SPACES.CLOSED_COMMITTEES(slug))).data,

  reopenCommittee: async (slug: string, committee: string): Promise<void> => {
    await apiClient.post(`${COMMUNITY_SPACES.CLOSED_COMMITTEES(slug)}/${committee}`);
  },

  /** Takes the own address of the committee or working group. Only a VOCHE admin closes a whole community */
  closeCommittee: async (slug: string): Promise<void> => { await apiClient.post(COMMUNITY_SPACES.CLOSE(slug)); },

  /** null takes it away */
  setPicture: async (slug: string, picture: 'logo' | 'banner', file: File | null): Promise<void> => {
    if (!file) {
      await apiClient.delete(COMMUNITY_SPACES.PICTURE(slug, picture));
      return;
    }
    const form = new FormData();
    form.append('file', file);
    await apiClient.put(COMMUNITY_SPACES.PICTURE(slug, picture), form, { headers: { 'Content-Type': 'multipart/form-data' } });
  },

  waitingPosts: async (slug: string): Promise<WaitingPost[]> => (await apiClient.get(COMMUNITY_SPACES.WAITING_POSTS(slug))).data,

  decidePost: async (slug: string, itemId: string, publish: boolean, reason?: string): Promise<void> => {
    await apiClient.post(`${COMMUNITY_SPACES.WAITING_POSTS(slug)}/${itemId}`, { publish, reason });
  },

  pinPost: async (slug: string, postId: string, pinned: boolean): Promise<void> => {
    await apiClient.put(COMMUNITY_SPACES.PIN(slug, postId), { pinned });
  },
};
