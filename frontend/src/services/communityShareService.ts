import { apiClient } from '../lib/apiClient';
import { COMMUNITY_SHARES } from '../lib/api';

/** What a community can share with other communities, or with all of VOCHE. */
export type ShareKind = 'post' | 'event' | 'resource';

export interface SharedPlace {
  share_id: string;
  /** Both empty: all of VOCHE */
  to_slug?: string | null;
  to_name?: string | null;
  status: 'pending' | 'accepted' | 'declined';
  shared_by_name?: string | null;
  created_at: string;
  can_stop: boolean;
}

export interface ItemShares {
  /** Why this person can't share it anywhere else */
  why_not?: string | null;
  shares: SharedPlace[];
}

/** Something from another community that shows here, or waits for a yes. */
export interface ReceivedShare {
  share_id: string;
  kind: ShareKind;
  title: string;
  text?: string | null;
  link: string;
  event_date?: string | null;
  /** With all of VOCHE it is news, on the front page */
  is_announcement: boolean;
  from_name: string;
  from_slug: string;
  shared_by_name?: string | null;
  status: 'pending' | 'accepted';
  created_at: string;
}

export const communityShareService = {
  /** For its moderators. Without a community: what was shared with all of VOCHE, for the VOCHE Team. */
  received: async (community?: string): Promise<ReceivedShare[]> => (await apiClient.get(COMMUNITY_SHARES.LIST, { params: { community } })).data,

  /** Accept it, decline it, or later take it out again */
  decide: async (shareId: string, accept: boolean): Promise<void> => { await apiClient.put(COMMUNITY_SHARES.SHARE(shareId), { accept }); },

  stop: async (shareId: string): Promise<void> => { await apiClient.delete(COMMUNITY_SHARES.SHARE(shareId)); },

  places: async (kind: ShareKind, id: string): Promise<ItemShares> => (await apiClient.get(COMMUNITY_SHARES.ITEM(kind, id))).data,

  /** community: its address, or null for all of VOCHE */
  share: async (kind: ShareKind, id: string, community: string | null): Promise<{ status: 'pending' | 'accepted' }> =>
    (await apiClient.post(COMMUNITY_SHARES.ITEM(kind, id), { community })).data,
};
