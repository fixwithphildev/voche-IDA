import { apiClient } from '../lib/apiClient';
import { COMMUNITY_SPACES } from '../lib/api';

/** Each role can do what the ones before it can. */
export type SpaceRole = 'guest' | 'member' | 'moderator' | 'admin' | 'owner';
export type SpaceVisibility = 'public' | 'listed' | 'hidden';
export type SpaceJoining = 'open' | 'request' | 'invite';
export type SpaceColour = 'blue' | 'teal' | 'purple' | 'coral' | 'green' | 'ink';

/** A community with its own page, members and admins. */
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
}

export interface Space extends SpaceSummary {
  community_id: string;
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

export interface SpaceSettings {
  description: string;
  rules: string;
  colour: SpaceColour;
  visibility: SpaceVisibility;
  joining: SpaceJoining;
}

export interface WaitingPost {
  post_id: string;
  community_id: string;
  title: string;
  content: string;
  post_type: string;
  author_name?: string | null;
  created_at: string;
  was_edited: boolean;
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

  setLogo: async (slug: string, file: File): Promise<void> => {
    const form = new FormData();
    form.append('file', file);
    await apiClient.put(COMMUNITY_SPACES.LOGO(slug), form, { headers: { 'Content-Type': 'multipart/form-data' } });
  },

  removeLogo: async (slug: string): Promise<void> => { await apiClient.delete(COMMUNITY_SPACES.LOGO(slug)); },

  waitingPosts: async (slug: string): Promise<WaitingPost[]> => (await apiClient.get(COMMUNITY_SPACES.WAITING_POSTS(slug))).data,

  decidePost: async (slug: string, postId: string, publish: boolean, reason?: string): Promise<void> => {
    await apiClient.post(`${COMMUNITY_SPACES.WAITING_POSTS(slug)}/${postId}`, { publish, reason });
  },

  pinPost: async (slug: string, postId: string, pinned: boolean): Promise<void> => {
    await apiClient.put(COMMUNITY_SPACES.PIN(slug, postId), { pinned });
  },
};
