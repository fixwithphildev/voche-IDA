/**
 * The labels and tags every public block carries (requests, trials, guides, stories, people...).
 *
 * Mirrors backend/app/schemas/blocks.py; docs/contracts/shared-blocks.md describes it.
 * Change the three together.
 */

/** One per block. Set by the platform, never sent by the user. */
export type TrustLabel =
  | 'verified_health_worker'
  | 'verified_organisation'
  | 'lived_experience'
  | 'expert_reviewed'
  | 'sponsored'
  | 'automated_feed';

/** 'patient' covers patients and caregivers. */
export type Audience = 'patient' | 'health_worker' | 'researcher' | 'corporate' | 'everyone';

export type Language = 'en' | 'fr' | 'es' | 'ar';

/** The 4 tags. */
export interface BlockTags {
  topic_ids: string[];
  /** ISO 3166 codes or regions, e.g. KE, US-CA, EAST_AFRICA. Empty means anywhere. */
  place_codes: string[];
  language: Language;
  audience: Audience;
}

export interface BlockLabels extends BlockTags {
  trust_label: TrustLabel;
}

/** Everything a report can be about. The API refuses types that don't exist on the platform yet. */
export type ReportTargetType =
  | 'post' | 'comment' | 'resource'
  | 'user' | 'organisation'
  | 'trial' | 'treatment' | 'guide' | 'output'
  | 'story' | 'experience_review' | 'question' | 'answer'
  | 'event' | 'course' | 'funding_call' | 'request'
  | 'message' | 'group';

export type ReportReason =
  | 'misinformation' | 'harassment' | 'spam' | 'medical_advice' | 'side_effect'
  | 'self_harm' | 'inappropriate_content' | 'other';

/** What each type is called in a sentence: "Report this trial". */
export const REPORT_TARGET_NAMES: Record<ReportTargetType, string> = {
  post: 'post',
  comment: 'reply',
  resource: 'resource',
  user: 'person',
  organisation: 'organisation',
  trial: 'trial',
  treatment: 'treatment',
  guide: 'guide',
  output: 'publication',
  story: 'story',
  experience_review: 'review',
  question: 'question',
  answer: 'answer',
  event: 'event',
  course: 'course',
  funding_call: 'funding call',
  request: 'request',
  message: 'message',
  group: 'group',
};

/** What a BlockCard can show. */
export type BlockKind = 'topic' | 'trial' | 'guide' | 'review' | 'request' | 'event' | 'resource';

/** One block of any kind, as shown on a card. Mirrors backend/app/schemas/topics.py. */
export interface BlockHit extends BlockTags {
  block_type: string;
  id: string;
  title: string;
  summary: string | null;
  url: string;
  meta: Record<string, unknown>;
  /** Only where something backs it. */
  trust_label: TrustLabel | null;
}

export interface BlockSection {
  items: BlockHit[];
  total: number;
}

export interface TopicCard extends BlockTags {
  id: string;
  slug: string;
  name: string;
  topic_type: 'condition' | 'theme';
  plain_summary: string;
  is_featured: boolean;
}

export interface TopicDetail extends TopicCard {
  key_facts: string[];
  following: boolean;
  /** False for a draft or hidden topic: only admins see it. */
  is_published: boolean;
  updated_at: string;
}

/** What can belong to a topic. Requests carry their own topics, and a review has those of its trial. */
export type LinkKind = 'trial' | 'guide' | 'event' | 'resource';

/** A topic as the admin portal lists it. */
export interface TopicRow extends TopicDetail {
  followers: number;
  links: Partial<Record<LinkKind, number>>;
}

export interface TopicValues extends Omit<BlockTags, 'topic_ids'> {
  name: string;
  slug: string;
  topic_type: TopicCard['topic_type'];
  plain_summary: string;
  key_facts: string[];
  is_featured: boolean;
}

export interface LinkChoice {
  id: string;
  title: string;
  note: string | null;
  is_public: boolean;
}

export interface TopicHub {
  topic: TopicDetail;
  /** Keyed by section name: trials, requests, events, resources... */
  sections: Partial<Record<string, BlockSection>>;
}

export interface GuideCard extends BlockTags {
  id: string;
  slug: string;
  title: string;
  reading_time_mins: number | null;
  last_reviewed_at: string | null;
  is_universal_trial_guide: boolean;
  /** Only where a reviewer is named. */
  trust_label: TrustLabel | null;
}

export type GuideStatus = 'draft' | 'published' | 'archived';

export interface Reviewer {
  id: string;
  name: string;
  role_title: string;
}

export interface GuideDetail extends GuideCard {
  body_markdown: string;
  reviewers: Reviewer[];
  patient_coauthored: boolean;
  topics: TopicCard[];
  /** Only admins see a guide that isn't published. */
  status: GuideStatus;
  updated_at: string;
}

/** A guide as the admin portal lists it. */
export interface GuideRow extends GuideCard {
  status: GuideStatus;
  updated_at: string;
  topic_names: string[];
  reviewer_names: string[];
}

export interface GuideValues extends BlockTags {
  title: string;
  slug: string;
  body_markdown: string;
  is_universal_trial_guide: boolean;
  patient_coauthored: boolean;
  reviewer_ids: string[];
}

export interface TrialRelated {
  events: BlockHit[];
  resources: BlockHit[];
  events_total: number;
  resources_total: number;
}

export type RatingKey = 'communication' | 'burden' | 'travel' | 'support' | 'overall';

/** What each rating is called, in the order shown. */
export const RATING_LABELS: Record<RatingKey, string> = {
  overall: 'Overall',
  communication: 'Communication',
  burden: 'Time and effort',
  travel: 'Travel',
  support: 'Support',
};

export interface ExperienceReview {
  id: string;
  author_name: string;
  communication_rating: number | null;
  burden_rating: number | null;
  travel_rating: number | null;
  support_rating: number | null;
  overall_rating: number;
  review_text: string | null;
  participation_date: string | null;
  enrolled_via_voche: boolean;
  trust_label: TrustLabel;
  created_at: string;
  is_mine: boolean;
}

export interface ReviewList {
  reviews: ExperienceReview[];
  count: number;
  averages: Record<RatingKey, number | null>;
}

export interface ReviewInput {
  communication_rating?: number;
  burden_rating?: number;
  travel_rating?: number;
  support_rating?: number;
  overall_rating: number;
  review_text?: string;
  participation_date: string;
  is_anonymous_public: boolean;
  consent: true;
  about_trial_conduct: true;
}
