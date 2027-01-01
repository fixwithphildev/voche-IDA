import { apiClient } from '../lib/apiClient';
import { CLINICAL, GUIDES } from '../lib/api';
import type { GuideCard, GuideDetail, GuideRow, GuideStatus, GuideValues, Reviewer } from '../types/blocks';

export const guideService = {
  async list(filters: { topicId?: string; q?: string } = {}): Promise<GuideCard[]> {
    const params = { topic_id: filters.topicId, q: filters.q || undefined };
    return (await apiClient.get<GuideCard[]>(GUIDES.LIST, { params })).data;
  },

  async bySlug(slug: string): Promise<GuideDetail> {
    return (await apiClient.get<GuideDetail>(GUIDES.BY_SLUG(slug))).data;
  },

  async forTrial(trialId: string): Promise<GuideCard[]> {
    return (await apiClient.get<GuideCard[]>(CLINICAL.TRIAL_GUIDES(trialId))).data;
  },

  // For admins
  all: async (): Promise<GuideRow[]> => (await apiClient.get(GUIDES.ALL)).data,

  reviewers: async (q: string): Promise<Reviewer[]> =>
    (await apiClient.get(GUIDES.REVIEWERS, { params: { q: q || undefined } })).data,

  create: async (values: GuideValues & { status: GuideStatus }): Promise<GuideDetail> =>
    (await apiClient.post(GUIDES.LIST, values)).data,

  /** version is the updated_at of the text that was changed: refused if someone else was faster. */
  update: async (id: string, change: Partial<GuideValues> & { status?: GuideStatus; mark_reviewed?: boolean; version?: string }): Promise<GuideDetail> =>
    (await apiClient.patch(GUIDES.ONE(id), change)).data,
};
