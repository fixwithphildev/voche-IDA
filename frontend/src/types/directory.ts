/**
 * The people directory. Mirrors backend/app/schemas/directory.py.
 */
import type { TrustLabel } from './blocks';

export interface DirectoryOrganisation {
  id: string;
  name: string;
}

/** What someone wrote for the directory. Countries and languages are ISO codes (utils/places.ts). */
export interface DirectoryText {
  role_title: string | null;
  country: string | null;
  about: string | null;
  languages: string[];
  topics: string[];
  link: string | null;
}

export interface DirectoryPerson extends DirectoryText {
  user_id: string;
  display_name: string;
  avatar?: string | null;
  user_type?: string | null;
  trust_label?: TrustLabel | null;
  organisations: DirectoryOrganisation[];
  is_me: boolean;
}

export interface DirectoryPage {
  data: DirectoryPerson[];
  meta: { total: number; page: number; limit: number; pages: number };
}

export interface DirectorySearch {
  q?: string;
  user_type?: string;
  country?: string;
  organisation_id?: string;
  /** The address of a community I am in */
  community?: string;
  page?: number;
}

/** Only choices that lead to someone. */
export interface DirectoryFilters {
  user_types: string[];
  countries: string[];
  organisations: DirectoryOrganisation[];
  communities: { slug: string; name: string; parent_name?: string | null }[];
}

export interface MyDirectoryProfile extends DirectoryText {
  /** Null: I am not in the directory. Refused is also: taken out by the VOCHE Team. */
  status: 'pending' | 'listed' | 'refused' | null;
  reason?: string | null;
  submitted_at?: string | null;
  /** As others see them */
  organisations: DirectoryOrganisation[];
}

export interface WaitingProfile extends DirectoryPerson {
  email: string;
  submitted_at: string;
}
