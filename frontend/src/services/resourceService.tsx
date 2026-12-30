import { apiClient } from "../lib/apiClient";
import { RESOURCES } from "../lib/api";
import type { Resource } from "../types/db";
import type { PrivateLink } from "../lib/privateLinks";

export interface ResourceFilters {
  search?: string;
  type?: string;
  category?: string;
  page?: number;
  limit?: number;
  sort?: string;
  language?: string; // its code
  diseaseArea?: string;
  featured?: boolean;
  /** The resources of this community. Without it: those for all of VOCHE */
  communityId?: string;
}

export interface ResourcesResponse {
  data: Resource[];
  meta: {
    total: number;
    page: number;
    limit: number;
    pages: number;
  };
}

export const resourceService = {
  getAll: async (filters: ResourceFilters = {}): Promise<ResourcesResponse> => {
    const params = new URLSearchParams();
    if (filters.search) params.append("search", filters.search);
    if (filters.type && filters.type !== "all")
      params.append("type", filters.type);
    if (filters.category && filters.category !== "All")
      params.append("category", filters.category);
    if (filters.sort) params.append("sort", filters.sort);
    if (filters.page) params.append("page", String(filters.page));
    if (filters.limit) params.append("limit", String(filters.limit));
    if (filters.language && filters.language !== "All")
      params.append("language", filters.language);
    if (filters.diseaseArea && filters.diseaseArea !== "All")
      params.append("disease_area", filters.diseaseArea);
    if (filters.featured !== undefined && filters.featured !== null)
      params.append("featured", String(filters.featured));
    if (filters.communityId) params.append("community_id", filters.communityId);

    const response = await apiClient.get<ResourcesResponse>(
      `${RESOURCES.LIST}?${params.toString()}`,
    );
    return response.data;
  },

  // Fetch single resource
  getById: async (id: string): Promise<Resource> => {
    const response = await apiClient.get<Resource>(RESOURCES.DETAILS(id));
    return response.data;
  },

  canAccess: (requiresAuth: boolean, isAuthenticated: boolean): boolean => {
    if (!requiresAuth) return true;
    return isAuthenticated;
  },

  rateResource: async (
    id: string,
    rating: number,
    review?: string,
  ): Promise<{ new_average: number }> => {
    const response = await apiClient.post(RESOURCES.RATE(id), {
      rating,
      review,
    });
    return response.data?.data ?? response.data;
  },

  updateProgress: async (
    id: string,
    progress: number,
    last_position?: string,
  ): Promise<void> => {
    await apiClient.patch(RESOURCES.PROGRESS(id), { progress, last_position });
  },

  // ── Sharing resources ────────────────────────────────────────────────
  canSubmit: async (): Promise<{ can_submit: boolean; reason?: string | null }> => {
    const response = await apiClient.get(RESOURCES.CAN_SUBMIT);
    return response.data;
  },

  /** Sends the form as multipart: the file (if any) and the text fields. */
  submit: async (form: FormData): Promise<Resource> => {
    const response = await apiClient.post<Resource>(RESOURCES.SUBMIT, form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return response.data;
  },

  /** The whole form again. Without a new file, keep_file says whether the old one stays. */
  change: async (id: string, form: FormData): Promise<Resource> => {
    const response = await apiClient.put<Resource>(RESOURCES.DETAILS(id), form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return response.data;
  },

  /** Nobody else sees it any more. A moderator gives a reason. */
  takeOut: async (id: string, reason: string): Promise<void> => {
    await apiClient.post(RESOURCES.TAKE_OUT(id), { reason });
  },

  putBack: async (id: string): Promise<void> => {
    await apiClient.post(RESOURCES.PUT_BACK(id));
  },

  /** What moderators took out: in one community, or of what is for all of VOCHE. Only for those who can put it back. */
  getTakenOut: async (communityId?: string): Promise<Resource[]> => {
    const response = await apiClient.get<ResourcesResponse>(RESOURCES.TAKEN_OUT, { params: { limit: 100, community_id: communityId } });
    return response.data.data;
  },

  getMine: async (): Promise<ResourcesResponse> => {
    const response = await apiClient.get<ResourcesResponse>(RESOURCES.MINE, { params: { limit: 100 } });
    return response.data;
  },

  /**
   * Counts the download and says whether the resource is an uploaded file or a web link.
   * For a file, download_url works for a few minutes and downloads it.
   */
  getDownload: async (
    id: string,
  ): Promise<{ has_file: boolean; download_url?: string | null; expires_at?: string; file_name?: string | null }> => {
    const response = await apiClient.get(RESOURCES.DOWNLOAD(id));
    return response.data;
  },

  /** A link to view or play the uploaded file. It works for a few minutes; sign-in rules are checked first. */
  getFileLink: async (id: string): Promise<PrivateLink> => {
    const response = await apiClient.get(RESOURCES.FILE(id));
    return response.data;
  },
};

export default resourceService;
