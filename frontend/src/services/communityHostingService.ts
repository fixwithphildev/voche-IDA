import { apiClient } from '../lib/apiClient';
import { COMMUNITY_HOSTING } from '../lib/api';
import type { CommitteeAddress, NewCommittee, SpaceVisibility } from './communitySpaceService';

/** What was agreed with the organisation: VOCHE's own, free for a member of IDA, or a yearly fee. Only written down. */
export type Hosting = 'own' | 'member' | 'fee';

export interface CommunityRequestText {
  organisation: string;
  /** Of the community */
  name: string;
  purpose: string;
  run_by: string;
  link: string;
  /** ISO code, as es */
  language: string;
  /** Is the organisation a member of IDA */
  membership: 'yes' | 'no' | 'unsure';
}

type SavedText = Omit<CommunityRequestText, 'link'> & { link?: string | null };

export interface CommunityRequest extends SavedText {
  id: string;
  status: 'pending' | 'approved' | 'refused';
  submitted_at: string;
  /** Why not */
  reason?: string | null;
  /** The community that a yes made, while it is open */
  community_slug?: string | null;
}

export interface WaitingCommunityRequest extends SavedText {
  id: string;
  submitted_at: string;
  user_id: string;
  display_name: string;
  email: string;
  refused_before: number;
}

export interface HostedCommunity {
  slug: string;
  name: string;
  visibility: SpaceVisibility;
  hosting: Hosting;
  is_open: boolean;
  member_count: number;
  owners: string[];
}

export interface NewCommunity extends NewCommittee { language: string; hosting: Hosting }

/** submitted_at: the version that was read. If they changed it since, the server says so. */
export type CommunityRequestDecision = { submitted_at: string } & ({ approve: true; name: string; hosting: Hosting } | { approve: false; reason: string });

export const communityHostingService = {
  /** What I asked for, the last one first */
  mine: async (): Promise<CommunityRequest[]> => (await apiClient.get(COMMUNITY_HOSTING.MINE)).data,

  /** Asks, or changes what still waits */
  ask: async (request: CommunityRequestText): Promise<CommunityRequest[]> => (await apiClient.put(COMMUNITY_HOSTING.MINE, request)).data,

  takeBack: async (): Promise<void> => { await apiClient.delete(COMMUNITY_HOSTING.MINE); },

  // ------------------------------------------------------------------
  // The VOCHE admins
  // ------------------------------------------------------------------
  overview: async (): Promise<{ waiting: WaitingCommunityRequest[]; communities: HostedCommunity[] }> => (await apiClient.get(COMMUNITY_HOSTING.ALL)).data,

  start: async (community: NewCommunity): Promise<CommitteeAddress> => (await apiClient.post(COMMUNITY_HOSTING.ALL, community)).data,

  decide: async (requestId: string, decision: CommunityRequestDecision): Promise<void> => {
    await apiClient.post(COMMUNITY_HOSTING.DECISION(requestId), decision);
  },

  setHosting: async (slug: string, hosting: Hosting): Promise<void> => { await apiClient.put(COMMUNITY_HOSTING.COMMUNITY(slug), { hosting }); },

  openAgain: async (slug: string): Promise<void> => { await apiClient.post(COMMUNITY_HOSTING.OPEN(slug)); },
};
