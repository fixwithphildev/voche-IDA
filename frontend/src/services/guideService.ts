import { apiClient } from '../lib/apiClient';
import { CLINICAL, GUIDES } from '../lib/api';
import type { GuideCard, GuideDetail } from '../types/blocks';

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
};
