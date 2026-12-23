import { apiClient } from '../lib/apiClient';
import { STAFF } from '../lib/api';

export type StaffRole = 'superadmin' | 'hr' | 'admin' | 'editor' | 'viewer';

/** One of the main bodies that run VOCHE together. */
export interface StaffBody {
  org_id: string;
  name: string;
  short_name?: string | null;
  country: string;
  description?: string | null;
  website?: string | null;
  contact_email: string;
  staff_count: number;
  my_role?: StaffRole | null;
  can_edit: boolean;
}

export interface StaffMe {
  email: string;
  superadmin: boolean;
  hr: boolean;
  can_manage_people: boolean;
  sees_all_bodies: boolean;
  bodies: StaffBody[];
}

export interface StaffPerson {
  id: string;
  full_name: string;
  role: StaffRole;
  /** None: works across all bodies */
  org_id?: string | null;
  body_name?: string | null;
  is_active: boolean;
  /** Only for superadmins, HR and the body's admins, like last_seen_at */
  email?: string | null;
  last_seen_at?: string | null;
  is_me: boolean;
}

export interface NewStaffPerson {
  full_name: string;
  email: string;
  role: StaffRole;
  org_id?: string;
}

export type BodyDetails = Pick<StaffBody, 'description' | 'website' | 'contact_email' | 'country'>;

export const staffService = {
  me: async (): Promise<StaffMe> => (await apiClient.get(STAFF.ME)).data,
  people: async (): Promise<StaffPerson[]> => (await apiClient.get(STAFF.PEOPLE)).data,
  addPerson: async (person: NewStaffPerson): Promise<StaffPerson> => (await apiClient.post(STAFF.PEOPLE, person)).data,
  updatePerson: async (id: string, changes: Partial<Pick<StaffPerson, 'full_name' | 'role' | 'is_active'>>): Promise<StaffPerson> =>
    (await apiClient.patch(STAFF.PERSON(id), changes)).data,
  updateBody: async (orgId: string, changes: Partial<BodyDetails>): Promise<StaffBody> =>
    (await apiClient.patch(STAFF.BODY(orgId), changes)).data,
};
