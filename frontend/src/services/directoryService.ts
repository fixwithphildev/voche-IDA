import { apiClient } from '../lib/apiClient';
import { DIRECTORY } from '../lib/api';
import type {
  DirectoryFilters, DirectoryPage, DirectoryPerson, DirectorySearch, DirectoryText, MyDirectoryProfile, WaitingProfile,
} from '../types/directory';

export const directoryService = {
  search: async (params: DirectorySearch): Promise<DirectoryPage> => (await apiClient.get(DIRECTORY.LIST, { params })).data,

  filters: async (): Promise<DirectoryFilters> => (await apiClient.get(DIRECTORY.FILTERS)).data,

  person: async (userId: string): Promise<DirectoryPerson> => (await apiClient.get(DIRECTORY.PERSON(userId))).data,

  mine: async (): Promise<MyDirectoryProfile> => (await apiClient.get(DIRECTORY.ME)).data,

  /** Asks to be listed, or changes what my profile says. */
  save: async (profile: DirectoryText): Promise<MyDirectoryProfile> => (await apiClient.put(DIRECTORY.ME, profile)).data,

  leave: async (): Promise<void> => { await apiClient.delete(DIRECTORY.ME); },

  // ------------------------------------------------------------------
  // The VOCHE Team
  // ------------------------------------------------------------------
  waiting: async (): Promise<{ data: WaitingProfile[]; total: number }> => (await apiClient.get(DIRECTORY.WAITING)).data,

  /** submitted_at: the version that was read. If they changed it since, the server says so. */
  decide: async (userId: string, body: { decision: 'approve' | 'reject'; reason?: string; submitted_at: string }): Promise<void> => {
    await apiClient.post(DIRECTORY.DECISION(userId), body);
  },

  takeOut: async (userId: string, reason: string): Promise<void> => { await apiClient.post(DIRECTORY.TAKE_OUT(userId), { reason }); },
};
