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
}

export interface TopicHub {
  topic: TopicDetail;
  /** Keyed by section name: trials, requests, events, resources... */
  sections: Partial<Record<string, BlockSection>>;
}
