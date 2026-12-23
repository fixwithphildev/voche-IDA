import { apiClient } from '../lib/apiClient';
import { STAFF } from '../lib/api';
import { staffSession } from '../lib/staffSession';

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
  full_name?: string | null;
  /** Signed in at /staff/login. Otherwise: a VOCHE admin with their own account */
  staff_login: boolean;
  superadmin: boolean;
  hr: boolean;
  can_manage_people: boolean;
  can_make_codes: boolean;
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
  login_state?: LoginState | null;
  can_make_code: boolean;
  is_me: boolean;
}

/** ready: has a password. blocked: too many wrong tries, needs a new code. */
export type LoginState = 'no_code' | 'code_waiting' | 'code_expired' | 'ready' | 'blocked';

/** The one-time code is only in this answer. None if they already have a password. */
export interface StaffPersonWithCode extends StaffPerson {
  code?: string | null;
  code_expires_at?: string | null;
}

interface StaffSessionAnswer {
  access_token: string;
  expires_in: number;
}

export interface NewStaffPerson {
  full_name: string;
  email: string;
  role: StaffRole;
  org_id?: string;
}

export type BodyDetails = Pick<StaffBody, 'description' | 'website' | 'contact_email' | 'country'>;

const start = ({ access_token, expires_in }: StaffSessionAnswer) => staffSession.save(access_token, expires_in);

export const staffService = {
  signIn: async (email: string, password: string) =>
    start((await apiClient.post<StaffSessionAnswer>(STAFF.LOGIN, { email, password })).data),
  checkCode: async (email: string, code: string): Promise<void> => { await apiClient.post(STAFF.CHECK_CODE, { email, code }); },
  choosePassword: async (email: string, code: string, password: string) =>
    start((await apiClient.post<StaffSessionAnswer>(STAFF.CHOOSE_PASSWORD, { email, code, password })).data),
  signOut: async () => {
    try {
      await apiClient.post(STAFF.LOGOUT);
    } finally {
      staffSession.clear();
    }
  },
  me: async (): Promise<StaffMe> => (await apiClient.get(STAFF.ME)).data,
  people: async (): Promise<StaffPerson[]> => (await apiClient.get(STAFF.PEOPLE)).data,
  newCode: async (id: string): Promise<StaffPersonWithCode> => (await apiClient.post(STAFF.NEW_CODE(id))).data,
  addPerson: async (person: NewStaffPerson): Promise<StaffPersonWithCode> => (await apiClient.post(STAFF.PEOPLE, person)).data,
  updatePerson: async (id: string, changes: Partial<Pick<StaffPerson, 'full_name' | 'role' | 'is_active'>>): Promise<StaffPerson> =>
    (await apiClient.patch(STAFF.PERSON(id), changes)).data,
  updateBody: async (orgId: string, changes: Partial<BodyDetails>): Promise<StaffBody> =>
    (await apiClient.patch(STAFF.BODY(orgId), changes)).data,
};
