# 🏛 VochePlatform | Database Schema (MVP)

> **Architecture:** PERN Stack (PostgreSQL, Express/FastAPI, React, Node/Python)  
> **Standards:** Relational Integrity + AI-Ready JSONB + UUID Primary Keys

---

## 🛠 Technical Specification

| Feature         | Standard                            |
| :-------------- | :---------------------------------- |
| **Database**    | PostgreSQL 16+                      |
| **ORM**         | SQLAlchemy (Python) / Prisma (Node) |
| **Identity**    | UUID v4                             |
| **Timezone**    | UTC                                 |
| **Flexibility** | JSONB for unstructured AI data      |

---

## 📋 Table of Contents

1. [User Management](#user-management)
   - users
   - user_profiles
   - password_reset_tokens
2. [Clinical Trials](#clinical-trials)
   - clinical_trials
   - trial_sites
   - trial_saves
   - trial_alerts
3. [Community & Forums](#community--forums)
   - communities
   - forum_posts
   - comments
   - content_reports
4. [Organizations & Collaboration](#organizations--collaboration)
   - organizations
   - working_groups
   - organization_members
   - working_group_members
5. [Events & Resources](#events--resources)
   - events
   - event_registrations
   - resources
   - resource_ratings
6. [Surveys & Research](#surveys--research)
   - surveys
   - survey_questions
   - survey_responses
   - survey_completions
7. [System & Engagement](#system--engagement)
   - notifications
   - user_activity_log

---

## 1. User Management

### `users`
*Core identity and access control.*

| Field                  | Type              | Constraints       | Notes                                     |
| :--------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`                | `UUID`            | `PRIMARY KEY`     | Primary Identifier (v4)                   |
| 📧 `email`             | `VARCHAR(255)`    | `UNIQUE, NOT NULL`| Indexed Login Credential                  |
| 🔐 `password_hash`     | `VARCHAR(255)`    | `NOT NULL`        | Argon2 / Bcrypt Hash                      |
| 🎭 `user_type`         | `VARCHAR(50)`     | `NOT NULL`        | `patient`, `hcp`, `org_member`, `admin`   |
| 👤 `display_name`      | `VARCHAR(100)`    | `NOT NULL`        | Public-facing username                    |
| 📛 `first_name`        | `VARCHAR(100)`    | `NULL`            | User's first name                         |
| 📛 `last_name`         | `VARCHAR(100)`    | `NULL`            | User's last name                          |
| 🌍 `country`           | `VARCHAR(100)`    | `NULL`            | User's country (ISO code or name)         |
| 🗣️ `language_preference`| `VARCHAR(10)`    | `DEFAULT 'en'`    | Preferred language (ISO 639-1 code)       |
| 📊 `status`            | `VARCHAR(50)`     | `DEFAULT 'active'`| `active`, `suspended`, `pending`, `deleted`|
| ✅ `is_verified`       | `BOOLEAN`         | `DEFAULT FALSE`   | Email/Account verification status         |
| 🟢 `is_active`         | `BOOLEAN`         | `DEFAULT TRUE`    | Account active status                     |
| 📝 `profile_completed` | `BOOLEAN`         | `DEFAULT FALSE`   | Has user completed onboarding             |
| 📜 `consent_given`     | `BOOLEAN`         | `DEFAULT FALSE`   | GDPR/HIPAA consent acknowledgment         |
| 🖼️ `avatar`            | `TEXT`            | `NULL`            | Profile image URL                         |
| 📅 `created_at`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Account creation timestamp (UTC)          |
| 🕒 `last_login`        | `TIMESTAMP`       | `NULL`            | Security audit trail                      |
| 🔄 `updated_at`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Last profile update                       |

**Indexes:**
- `idx_users_email` on `email` (unique, for fast login lookup)
- `idx_users_user_type` on `user_type` (for role-based queries)
- `idx_users_status` on `status` (for active user queries)

**Constraints:**
- `CHECK (user_type IN ('patient', 'hcp', 'org_member', 'admin'))`
- `CHECK (status IN ('active', 'suspended', 'pending', 'deleted'))`

---

### `user_profiles`
*Extended user information and preferences.*

| Field                   | Type              | Constraints       | Notes                                     |
| :---------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `profile_id`         | `UUID`            | `PRIMARY KEY`     | Primary identifier                        |
| 👤 `user_id`            | `UUID`            | `FOREIGN KEY, UNIQUE`| References `users(id)` ON DELETE CASCADE|
| 🩺 `condition`          | `VARCHAR(255)`    | `NULL`            | Medical condition (for patients)          |
| 👨‍⚕️ `specialization`    | `VARCHAR(255)`    | `NULL`            | Medical specialization (for HCPs)         |
| 🆔 `license_number`     | `VARCHAR(100)`    | `NULL`            | Medical license number (for HCPs)         |
| 🏢 `organization_id`    | `UUID`            | `FOREIGN KEY, NULL`| References `organizations(org_id)`       |
| 📝 `bio`                | `TEXT`            | `NULL`            | User biography/about section              |
| 🏷️ `interests`          | `JSONB`           | `DEFAULT '[]'`    | Array of disease areas/topics of interest |
| 🔔 `notification_enabled`| `BOOLEAN`        | `DEFAULT TRUE`    | Master notification toggle                |
| 🌐 `location`           | `VARCHAR(255)`    | `NULL`            | City/region (for trial matching)          |
| 📊 `profile_visibility` | `VARCHAR(50)`     | `DEFAULT 'public'`| `public`, `community_only`, `private`     |
| 📧 `email_alerts`       | `BOOLEAN`         | `DEFAULT TRUE`    | Email notification preference             |
| 📱 `push_notifications` | `BOOLEAN`         | `DEFAULT FALSE`   | Push notification preference              |
| 🔒 `show_saved_trials`  | `BOOLEAN`         | `DEFAULT FALSE`   | Privacy: show saved trials publicly       |
| 🔒 `show_organization`  | `BOOLEAN`         | `NOT NULL, DEFAULT TRUE` | Privacy: listed as a member of their organisations and working groups |
| 📅 `created_at`         | `TIMESTAMP`       | `DEFAULT NOW()`   | Profile creation timestamp                |
| 🔄 `updated_at`         | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

**Indexes:**
- `idx_user_profiles_user_id` on `user_id` (unique)
- `idx_user_profiles_organization_id` on `organization_id`

**Constraints:**
- `CHECK (profile_visibility IN ('public', 'community_only', 'private'))`

---

### `password_reset_tokens`
*Secure password recovery management.*

| Field           | Type              | Constraints       | Notes                                     |
| :-------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`         | `UUID`            | `PRIMARY KEY`     | Token identifier                          |
| 👤 `user_id`    | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE CASCADE|
| 🎫 `token`      | `VARCHAR(255)`    | `UNIQUE, NOT NULL`| Cryptographically secure token            |
| ⏰ `created_at` | `TIMESTAMP`       | `DEFAULT NOW()`   | Token generation time                     |
| ⏳ `expires_at` | `TIMESTAMP`       | `NOT NULL`        | Token expiration (typically +1 hour)      |
| ✅ `used`       | `BOOLEAN`         | `DEFAULT FALSE`   | Has token been used                       |
| 🕒 `used_at`    | `TIMESTAMP`       | `NULL`            | When token was consumed                   |

**Indexes:**
- `idx_password_reset_tokens_token` on `token` (unique, for fast lookup)
- `idx_password_reset_tokens_user_id` on `user_id`
- `idx_password_reset_tokens_expires_at` on `expires_at` (for cleanup queries)

**Note:** Old tokens should be periodically cleaned up via scheduled job.

---

## 2. Clinical Trials

### `clinical_trials`
*Central registry of all clinical trial information.*

| Field                    | Type              | Constraints       | Notes                                     |
| :----------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `trial_id`            | `UUID`            | `PRIMARY KEY`     | Internal trial identifier                 |
| 🆔 `nct_id`              | `VARCHAR(50)`     | `UNIQUE, NULL`    | ClinicalTrials.gov NCT identifier         |
| 📌 `title`               | `VARCHAR(500)`    | `NOT NULL`        | Official trial title                      |
| 📄 `summary`             | `TEXT`            | `NULL`            | Plain-language trial description          |
| 🩺 `disease_area`        | `VARCHAR(255)`    | `NOT NULL`        | Primary disease/condition                 |
| 🔬 `phase`               | `VARCHAR(50)`     | `NOT NULL`        | `Phase 1`, `Phase 2`, `Phase 3`, `Phase 4`|
| 📊 `status`              | `VARCHAR(50)`     | `NOT NULL`        | `Recruiting`, `Active`, `Completed`, etc. |
| 🏢 `sponsor`             | `VARCHAR(255)`    | `NOT NULL`        | Sponsoring organization                   |
| 🌍 `countries`           | `JSONB`           | `DEFAULT '[]'`    | Array of countries where trial runs       |
| 📋 `eligibility_criteria`| `TEXT`            | `NULL`            | Inclusion/exclusion criteria              |
| 📅 `start_date`          | `DATE`            | `NULL`            | Trial start date                          |
| 🏁 `estimated_completion`| `DATE`            | `NULL`            | Expected completion date                  |
| 👥 `enrollment`          | `INTEGER`         | `DEFAULT 0`       | Current enrollment count                  |
| 🎯 `max_enrollment`      | `INTEGER`         | `NULL`            | Target enrollment                         |
| 📧 `contact`             | `VARCHAR(255)`    | `NULL`            | Primary contact information               |
| 📦 `metadata`            | `JSONB`           | `DEFAULT '{}'`    | Additional trial-specific data            |
| 🔄 `last_updated`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Last data sync/update timestamp           |
| 📅 `created_at`          | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation timestamp                 |

**Indexes:**
- `idx_clinical_trials_nct_id` on `nct_id` (unique)
- `idx_clinical_trials_disease_area` on `disease_area`
- `idx_clinical_trials_status` on `status`
- `idx_clinical_trials_phase` on `phase`
- Full-text search index on `title`, `summary` (PostgreSQL GIN/GIST)

**Constraints:**
- `CHECK (phase IN ('Phase 1', 'Phase 2', 'Phase 3', 'Phase 4', 'Post-Market'))`
- `CHECK (status IN ('Recruiting', 'Active', 'Completed', 'Suspended', 'Not yet recruiting'))`

---

### `trial_sites`
*Physical locations where trials are conducted.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `site_id`         | `UUID`            | `PRIMARY KEY`     | Site identifier                           |
| 🔬 `trial_id`        | `UUID`            | `FOREIGN KEY, NOT NULL`| References `clinical_trials(trial_id)`  |
| 🏥 `site_name`       | `VARCHAR(255)`    | `NOT NULL`        | Hospital/clinic name                      |
| 🌍 `country`         | `VARCHAR(100)`    | `NOT NULL`        | Country                                   |
| 🏙️ `city`            | `VARCHAR(100)`    | `NOT NULL`        | City                                      |
| 📍 `address`         | `TEXT`            | `NULL`            | Full address                              |
| 📧 `contact_email`   | `VARCHAR(255)`    | `NULL`            | Site contact email                        |
| ☎️ `contact_phone`   | `VARCHAR(50)`     | `NULL`            | Site contact phone                        |
| ✅ `is_recruiting`   | `BOOLEAN`         | `DEFAULT TRUE`    | Site actively recruiting                  |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation                           |

**Indexes:**
- `idx_trial_sites_trial_id` on `trial_id`
- `idx_trial_sites_country` on `country`

---

### `trial_saves`
*User bookmarks for trials.*

| Field           | Type              | Constraints       | Notes                                     |
| :-------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`         | `UUID`            | `PRIMARY KEY`     | Save record identifier                    |
| 👤 `user_id`    | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE CASCADE|
| 🔬 `trial_id`   | `UUID`            | `FOREIGN KEY, NOT NULL`| References `clinical_trials(trial_id)` ON DELETE CASCADE|
| 📝 `notes`      | `TEXT`            | `NULL`            | User's personal notes about trial         |
| 📅 `saved_at`   | `TIMESTAMP`       | `DEFAULT NOW()`   | When trial was saved                      |

**Indexes:**
- `idx_trial_saves_user_id` on `user_id`
- `idx_trial_saves_trial_id` on `trial_id`
- `unique_user_trial_save` UNIQUE(`user_id`, `trial_id`) - prevent duplicate saves

---

### `trial_alerts`
*User subscriptions for trial notifications.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `alert_id`        | `UUID`            | `PRIMARY KEY`     | Alert identifier                          |
| 👤 `user_id`         | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE CASCADE|
| 🔬 `trial_id`        | `UUID`            | `FOREIGN KEY, NULL`| Specific trial (or NULL for criteria-based)|
| 🩺 `disease_area`    | `VARCHAR(255)`    | `NULL`            | Disease area filter                       |
| 🌍 `location`        | `VARCHAR(255)`    | `NULL`            | Location preference                       |
| 🔬 `phase`           | `VARCHAR(50)`     | `NULL`            | Trial phase preference                    |
| 📦 `filter_criteria` | `JSONB`           | `DEFAULT '{}'`    | Additional filter criteria                |
| 🔔 `alert_frequency` | `VARCHAR(50)`     | `DEFAULT 'weekly'`| `instant`, `daily`, `weekly`              |
| 🕒 `last_notified`   | `TIMESTAMP`       | `NULL`            | Last notification sent                    |
| ✅ `is_active`       | `BOOLEAN`         | `DEFAULT TRUE`    | Alert enabled/disabled                    |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Alert creation timestamp                  |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

**Indexes:**
- `idx_trial_alerts_user_id` on `user_id`
- `idx_trial_alerts_is_active` on `is_active`

**Constraints:**
- `CHECK (alert_frequency IN ('instant', 'daily', 'weekly'))`

---

## 3. Community & Forums

### `communities`
*Forum categories and discussion groups.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `community_id`    | `UUID`            | `PRIMARY KEY`     | Community identifier                      |
| 📛 `name`            | `VARCHAR(255)`    | `UNIQUE, NOT NULL`| Community name/title                      |
| 📝 `description`     | `TEXT`            | `NULL`            | Community description                     |
| 🏷️ `type`            | `VARCHAR(50)`     | `NOT NULL`        | `disease_specific`, `general`, `hcp_only` |
| 🎨 `icon`            | `VARCHAR(255)`    | `NULL`            | Icon URL or emoji                         |
| 🛡️ `moderation_level`| `VARCHAR(50)`     | `DEFAULT 'open'`  | `open`, `pre_moderated`, `restricted`     |
| 👥 `member_count`    | `INTEGER`         | `DEFAULT 0`       | Total members                             |
| 📊 `post_count`      | `INTEGER`         | `DEFAULT 0`       | Total posts                               |
| ✅ `is_active`       | `BOOLEAN`         | `DEFAULT TRUE`    | Community active status                   |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Community creation timestamp              |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last activity timestamp                   |

**Indexes:**
- `idx_communities_type` on `type`
- `idx_communities_is_active` on `is_active`

**Constraints:**
- `CHECK (type IN ('disease_specific', 'general', 'hcp_only'))`
- `CHECK (moderation_level IN ('open', 'pre_moderated', 'restricted'))`

---

### `forum_posts`
*User-generated discussion threads.*

| Field                  | Type              | Constraints       | Notes                                     |
| :--------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `post_id`           | `UUID`            | `PRIMARY KEY`     | Post identifier                           |
| 👤 `user_id`           | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE SET NULL (preserve content)|
| 🏘️ `community_id`      | `UUID`            | `FOREIGN KEY, NOT NULL`| References `communities(community_id)`  |
| 📌 `title`             | `VARCHAR(500)`    | `NOT NULL`        | Post title                                |
| 📝 `content`           | `TEXT`            | `NOT NULL`        | Post content (supports markdown)          |
| 🏷️ `post_type`         | `VARCHAR(50)`     | `DEFAULT 'discussion'`| `question`, `story`, `discussion`, `announcement`|
| 🛡️ `moderation_status` | `VARCHAR(50)`     | `DEFAULT 'approved'`| `pending`, `approved`, `flagged`, `removed`|
| 📅 `created_at`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Post creation timestamp                   |
| 🔄 `updated_at`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Last edit timestamp                       |
| 👁️ `views_count`       | `INTEGER`         | `DEFAULT 0`       | Total views                               |
| 💬 `replies_count`     | `INTEGER`         | `DEFAULT 0`       | Total replies/comments                    |
| 👍 `upvotes_count`     | `INTEGER`         | `DEFAULT 0`       | Total likes/upvotes                       |
| 👎 `downvotes_count`   | `INTEGER`         | `DEFAULT 0`       | Total downvotes (optional)                |
| 📌 `is_pinned`         | `BOOLEAN`         | `DEFAULT FALSE`   | Pinned to top of community                |
| 🔒 `is_locked`         | `BOOLEAN`         | `DEFAULT FALSE`   | Prevents new replies                      |
| 🗑️ `is_deleted`        | `BOOLEAN`         | `DEFAULT FALSE`   | Soft delete flag                          |
| 🏷️ `tags`              | `JSONB`           | `DEFAULT '[]'`    | Array of tags                             |

**Indexes:**
- `idx_forum_posts_user_id` on `user_id`
- `idx_forum_posts_community_id` on `community_id`
- `idx_forum_posts_moderation_status` on `moderation_status`
- `idx_forum_posts_created_at` on `created_at` DESC (for recent posts)
- Full-text search index on `title`, `content`

**Constraints:**
- `CHECK (post_type IN ('question', 'story', 'discussion', 'announcement'))`
- `CHECK (moderation_status IN ('pending', 'approved', 'flagged', 'removed'))`

---

### `comments`
*Replies to forum posts.*

| Field                  | Type              | Constraints       | Notes                                     |
| :--------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `comment_id`        | `UUID`            | `PRIMARY KEY`     | Comment identifier                        |
| 📰 `post_id`           | `UUID`            | `FOREIGN KEY, NOT NULL`| References `forum_posts(post_id)` ON DELETE CASCADE|
| 👤 `user_id`           | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE SET NULL|
| 💬 `parent_comment_id` | `UUID`            | `FOREIGN KEY, NULL`| References `comments(comment_id)` for nested replies|
| 📝 `content`           | `TEXT`            | `NOT NULL`        | Comment content                           |
| 📅 `created_at`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Comment creation timestamp                |
| 🔄 `updated_at`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Last edit timestamp                       |
| 👍 `likes_count`       | `INTEGER`         | `DEFAULT 0`       | Total likes                               |
| 🛡️ `moderation_status` | `VARCHAR(50)`     | `DEFAULT 'approved'`| `pending`, `approved`, `flagged`, `removed`|
| 🗑️ `is_deleted`        | `BOOLEAN`         | `DEFAULT FALSE`   | Soft delete flag                          |

**Indexes:**
- `idx_comments_post_id` on `post_id`
- `idx_comments_user_id` on `user_id`
- `idx_comments_parent_comment_id` on `parent_comment_id`
- `idx_comments_created_at` on `created_at`

---

### `content_reports`
*User-flagged content for moderation.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `report_id`       | `UUID`            | `PRIMARY KEY`     | Report identifier                         |
| 👤 `reporter_id`     | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE SET NULL|
| 🏷️ `target_type`     | `VARCHAR(50)`     | `NOT NULL`        | `post`, `comment`, `user`                 |
| 🎯 `target_id`       | `UUID`            | `NOT NULL`        | ID of reported content                    |
| 📝 `target_content`  | `TEXT`            | `NULL`            | Snapshot of content at report time        |
| 🚩 `reason`          | `VARCHAR(100)`    | `NOT NULL`        | `misinformation`, `harassment`, `spam`, `medical_advice`|
| 📄 `description`     | `TEXT`            | `NULL`            | Additional reporter notes                 |
| 📊 `status`          | `VARCHAR(50)`     | `DEFAULT 'pending'`| `pending`, `reviewed`, `resolved`        |
| 👨‍💼 `moderator_id`    | `UUID`            | `FOREIGN KEY, NULL`| References `users(id)` - assigned moderator|
| 📝 `resolution_notes`| `TEXT`            | `NULL`            | Moderator's resolution notes              |
| ⚖️ `action_taken`    | `VARCHAR(100)`    | `NULL`            | `approved`, `removed`, `warned`, `banned` |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Report creation timestamp                 |
| 🔄 `resolved_at`     | `TIMESTAMP`       | `NULL`            | Resolution timestamp                      |

**Indexes:**
- `idx_content_reports_target` on `target_type`, `target_id`
- `idx_content_reports_status` on `status`
- `idx_content_reports_reporter_id` on `reporter_id`

**Constraints:**
- `CHECK (target_type IN ('post', 'comment', 'user'))`
- `CHECK (reason IN ('misinformation', 'harassment', 'spam', 'medical_advice', 'other'))`
- `CHECK (status IN ('pending', 'reviewed', 'resolved'))`

---

## 4. Organizations & Collaboration

### `organizations`
*Institutional partners and verified organizations.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `org_id`          | `UUID`            | `PRIMARY KEY`     | Organization identifier                   |
| 🏢 `org_name`        | `VARCHAR(255)`    | `UNIQUE, NOT NULL`| Official organization name                |
| 🏷️ `org_type`        | `VARCHAR(100)`    | `NOT NULL`        | `hospital`, `research_institution`, `advocacy_group`, `pharma`|
| 📝 `description`     | `TEXT`            | `NULL`            | Organization description                  |
| 🌍 `country`         | `VARCHAR(100)`    | `NOT NULL`        | Primary country of operation              |
| 🌐 `website`         | `VARCHAR(255)`    | `NULL`            | Organization website URL                  |
| 📊 `membership_status`| `VARCHAR(50)`    | `DEFAULT 'pending'`| `pending`, `partner`, `affiliated`, `verified`|
| 📅 `joined_date`     | `DATE`            | `DEFAULT NOW()`   | Platform join date                        |
| 📧 `contact_email`   | `VARCHAR(255)`    | `NOT NULL`        | Primary contact email                     |
| 🖼️ `logo`            | `VARCHAR(255)`    | `NULL`            | Logo image URL                            |
| 👥 `member_count`    | `INTEGER`         | `DEFAULT 0`       | Total members                             |
| 🔤 `short_name`      | `VARCHAR(20)`     | `NULL`            | For example `GHFC`                        |
| ⭐ `is_lead_body`    | `BOOLEAN`         | `DEFAULT FALSE`   | One of the main bodies that run VOCHE; they have staff in `staff_access` |
| 🔁 `checkin_every`   | `VARCHAR(20)`     | `DEFAULT 'two_weeks'` | How often its staff go through their tasks: `two_weeks` or `month` |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation timestamp                 |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

**Indexes:**
- `idx_organizations_org_type` on `org_type`
- `idx_organizations_country` on `country`

**Constraints:**
- `CHECK (org_type IN ('hospital', 'research_institution', 'advocacy_group', 'pharma', 'other'))`
- `CHECK (membership_status IN ('pending', 'partner', 'affiliated', 'verified'))`

---

### `staff_access`
*Who may open the staff area (`/staff`). People get in with the exact address listed here. How they sign in: `staff_logins`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`              | `UUID`            | `PRIMARY KEY`     | Entry identifier                          |
| 📧 `email`           | `VARCHAR(255)`    | `NOT NULL`        | Lower case                                |
| 👤 `full_name`       | `VARCHAR(255)`    | `NOT NULL`        | Name shown in the staff area              |
| 🏢 `org_id`          | `UUID`            | `FOREIGN KEY, NULL`| References `organizations(org_id)`; empty for `superadmin`, `hr` and `management` |
| 🎭 `role`            | `VARCHAR(20)`     | `NOT NULL`        | `superadmin`, `hr`, `management`, `admin`, `lead`, `editor`, `viewer` |
| ⚖️ `board`           | `VARCHAR(10)`     | `DEFAULT 'no'`    | The board room: `no`, `reads`, `keeps` (also adds and changes papers) |
| ✅ `is_active`       | `BOOLEAN`         | `DEFAULT TRUE`    | Switched off when somebody leaves         |
| 👮 `added_by`        | `UUID`            | `FOREIGN KEY, NULL`| References `users(id)`                   |
| 👀 `last_seen_at`    | `TIMESTAMP`       | `NULL`            | Last visit to the staff area              |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation timestamp                 |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

**Constraints:**
- `superadmin`, `hr` and `management` work across all bodies and have no `org_id`; the other roles always have one
- One entry per address in each body, and one entry per address across all bodies

---

### `staff_logins`
*How staff sign in (`/staff/login`), apart from any VOCHE account. The IT department or HR makes a one-time code; with it the person chooses a password. One login per address, whatever the number of bodies.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`              | `UUID`            | `PRIMARY KEY`     | Login identifier                          |
| 📧 `email`           | `VARCHAR(255)`    | `UNIQUE, NOT NULL`| Lower case, as in `staff_access`          |
| 🎫 `code_hash`       | `VARCHAR(255)`    | `NULL`            | The one-time code, hashed. Empty once used |
| ⏳ `code_expires_at` | `TIMESTAMP`       | `NULL`            | Seven days after the code was made        |
| 🔒 `password_hash`   | `VARCHAR(255)`    | `NULL`            | Empty until chosen, and again after a new code |
| 🚫 `failed_tries`    | `INTEGER`         | `DEFAULT 0`       | Wrong tries in a row. 5: wait 15 minutes. 10: a new code is needed |
| ⏸️ `locked_until`    | `TIMESTAMP`       | `NULL`            | End of the 15 minutes                     |
| 🔢 `session_version` | `INTEGER`         | `DEFAULT 1`       | Raised to end every open session          |
| 👀 `board_seen_at`   | `TIMESTAMP`       | `NULL`            | Last look at the board room. What came later is new |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation timestamp                 |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

---

### `staff_departments`
*The departments of each body, with the people who sign for its staff.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`              | `UUID`            | `PRIMARY KEY`     | Department identifier                     |
| 🏢 `org_id`          | `UUID`            | `FOREIGN KEY, NOT NULL`| References `organizations(org_id)`   |
| 📛 `name`            | `VARCHAR(100)`    | `NOT NULL`        | Once per body                             |
| 👤 `lead_id`         | `UUID`            | `FOREIGN KEY, NULL`| References `staff_access(id)`            |
| 👤 `hr_id`           | `UUID`            | `FOREIGN KEY, NULL`| References `staff_access(id)`; someone with the `hr` role |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation timestamp                 |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

---

### `staff_profiles`
*What someone does in the position they have in `staff_access`. The contract fields are only shown to the person, their lead, HR and management.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `staff_id`        | `UUID`            | `PRIMARY KEY, FOREIGN KEY`| References `staff_access(id)`     |
| 🏷️ `department_id`   | `UUID`            | `FOREIGN KEY, NULL`| References `staff_departments(id)`       |
| 💼 `job_title`       | `VARCHAR(120)`    | `NULL`            | For example `Policy Officer`              |
| 👤 `reports_to`      | `UUID`            | `FOREIGN KEY, NULL`| References `staff_access(id)`; instead of the department's lead |
| 💬 `pronouns`        | `VARCHAR(40)`     | `NULL`            | Filled in by the person, like the next five |
| 📍 `location`        | `VARCHAR(120)`    | `NULL`            | City and country                          |
| 🗓️ `working_days`    | `VARCHAR(120)`    | `NULL`            | For example `Monday to Wednesday`         |
| 📝 `responsibilities`| `VARCHAR(1000)`   | `NULL`            | What they look after                      |
| 🧠 `skills`          | `TEXT[]`          | `DEFAULT '{}'`    | Up to five                                |
| 🔗 `profile_link`    | `VARCHAR(255)`    | `NULL`            | LinkedIn or CV                            |
| 📄 `contract_type`   | `VARCHAR(20)`     | `NULL`            | Contract: `staff`, `contributor`, `intern`, `volunteer`, `consultant` |
| ⏱️ `weekly_hours`    | `NUMERIC(4,1)`    | `NULL`            | Contract                                  |
| 📅 `start_date`      | `DATE`            | `NULL`            | Contract                                  |
| 📅 `end_date`        | `DATE`            | `NULL`            | Contract; not before `start_date`         |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation timestamp                 |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

---

### `staff_agreements`
*Goals and learning agreements: signed by the person, their lead and HR, and only shown to these three and management. Once approved, the deliverables are in `staff_tasks` too, where the person's team sees them.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`              | `UUID`            | `PRIMARY KEY`     | Agreement identifier                      |
| 👤 `staff_id`        | `UUID`            | `FOREIGN KEY, NOT NULL`| References `staff_access(id)`; one open agreement at a time |
| 🚦 `status`          | `VARCHAR(20)`     | `DEFAULT 'draft'` | `draft`, `waiting_for_lead`, `changes_requested`, `waiting_for_hr`, `approved` |
| 📝 `summary`         | `VARCHAR(2000)`   | `NULL`            | What they will do in their role           |
| 🎯 `deliverables`    | `JSONB`           | `DEFAULT '[]'`    | 2 to 5: `what`, `done_when`, `target_date`|
| 🎓 `learning_goals`  | `JSONB`           | `DEFAULT '[]'`    | 1 to 3: `goal`, `type` (`on_the_job`, `training`) |
| 🔢 `round`           | `INTEGER`         | `DEFAULT 0`       | Raised each time the person signs         |
| ✍️ `person_signature`, `lead_signature`, `hr_signature` | `VARCHAR(255)` | `NULL` | The signer's typed name; cleared when changes are asked for |
| 👤 `lead_signed_by`, `hr_signed_by` | `UUID` | `FOREIGN KEY, NULL` | Reference `staff_access(id)`         |
| 📅 `person_signed_at`, `lead_signed_at`, `hr_signed_at` | `TIMESTAMP` | `NULL` | When each of them signed       |
| 💬 `changes_text`, `changes_by`, `changes_at` | `VARCHAR`, `TIMESTAMP` | `NULL` | The last time changes were asked for |
| 📄 `details`         | `JSONB`           | `NULL`            | The person's name, job title, body, department, contract type and start date on the day of approval |
| 📎 `pdf`             | `BYTEA`           | `NULL`            | The signed agreement, made on approval    |
| 📥 `imported_at`     | `TIMESTAMP`       | `NULL`            | It comes from HR's list. If approved, it was signed before VOCHE and has no `pdf` |
| 🔗 `old_link`        | `VARCHAR(500)`    | `NULL`            | Where the signed PDF from before VOCHE is |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation timestamp                 |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

---

### `staff_tasks`
*What someone in the staff area has to do, and how far it is. The deliverables of an agreement become tasks when HR approves it.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`              | `UUID`            | `PRIMARY KEY`     | Task identifier                           |
| 👤 `staff_id`        | `UUID`            | `FOREIGN KEY, NOT NULL`| References `staff_access(id)`; whose task it is |
| 🏷️ `kind`            | `VARCHAR(20)`     | `NOT NULL`        | `deliverable`, `assigned` (by the lead or HR), `own`, `meeting` (an action item), `project` (of a project). Like `own`, nobody confirms the last two |
| 📄 `agreement_id`, `number` | `UUID`, `SMALLINT` | `FOREIGN KEY, NULL` | Only for a deliverable: which one of which agreement |
| 🗒️ `meeting_id`      | `UUID`            | `FOREIGN KEY, NULL`| Only for an action item: references `staff_meetings(id)`. Empty once the notes are removed |
| 📁 `project_id`      | `UUID`            | `FOREIGN KEY, NULL`| Only for a task of a project: references `staff_projects(id)`. Empty once it is removed |
| 👤 `assigned_by`     | `UUID`            | `FOREIGN KEY, NULL`| References `staff_access(id)`            |
| 📝 `title`           | `VARCHAR(500)`    | `NOT NULL`        | What has to be done                       |
| 📝 `details`         | `VARCHAR(2000)`   | `NULL`            | For a deliverable: how you know it is done |
| 📅 `due_date`        | `DATE`            | `NOT NULL`        | Late once this day has passed             |
| 🚦 `status`          | `VARCHAR(20)`     | `DEFAULT 'not_started'` | `not_started`, `in_progress`, `blocked`, `done` (says the person), `confirmed` (by the lead or HR) |
| 👥 `shared`          | `BOOLEAN`         | `DEFAULT FALSE`   | The person's department and the people with the same lead see it too; always for a deliverable |
| 📅 `done_at`, `confirmed_at` | `TIMESTAMP` | `NULL`          | When it got that status                   |
| 👤 `confirmed_by`    | `UUID`            | `FOREIGN KEY, NULL`| References `staff_access(id)`            |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation timestamp                 |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

---

### `staff_task_notes`
*What happened to a task: a new status, a comment, or both.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`              | `UUID`            | `PRIMARY KEY`     | Note identifier                           |
| 📋 `task_id`         | `UUID`            | `FOREIGN KEY, NOT NULL`| References `staff_tasks(id)`         |
| 👤 `author_id`       | `UUID`            | `FOREIGN KEY, NULL`| References `staff_access(id)`            |
| 🚦 `status`          | `VARCHAR(20)`     | `NULL`            | The new status, if it changed             |
| 💬 `text`            | `VARCHAR(1000)`   | `NULL`            | The comment                               |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT CLOCK_TIMESTAMP()` | Record creation timestamp       |

---

### `staff_checkins`
*Each time someone went through their open tasks. How often they are asked to is `organizations.checkin_every`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`              | `UUID`            | `PRIMARY KEY`     | Check-in identifier                       |
| 👤 `staff_id`        | `UUID`            | `FOREIGN KEY, NOT NULL`| References `staff_access(id)`        |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | When they checked in                      |

---

### `staff_onboarding_steps`
*What a new colleague goes through in their first weeks. HR and the IT department write the steps; everyone who starts gets those that fit their body, department and role.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`              | `UUID`            | `PRIMARY KEY`     | Step identifier                           |
| 📝 `title`           | `VARCHAR(200)`    | `NOT NULL`        | What has to be done                       |
| 📝 `details`         | `VARCHAR(1000)`   | `NULL`            | How                                       |
| 🔗 `link`            | `VARCHAR(500)`    | `NULL`            | Where                                     |
| 📅 `days`            | `SMALLINT`        | `NOT NULL`        | Due this many days after the start date   |
| 🏢 `org_id`          | `UUID`            | `FOREIGN KEY, NULL`| References `organizations(org_id)`; empty for every body |
| 🏷️ `department_id`   | `UUID`            | `FOREIGN KEY, NULL`| References `staff_departments(id)`; empty for every department |
| 👥 `role`            | `VARCHAR(20)`     | `NULL`            | As in `staff_access`; empty for every role |
| ✅ `ticked_by`       | `VARCHAR(20)`     | `NOT NULL`        | `person`, `lead`, `hr`, or what VOCHE sees by itself: `signed_in`, `details`, `agreement` |
| 📅 `removed_at`      | `TIMESTAMP`       | `NULL`            | Not for anyone new; those who ticked it keep it |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation timestamp                 |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

---

### `staff_onboarding`
*Who has a checklist. It starts by itself for those who start soon or started in the last 30 days, or HR starts it.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `staff_id`        | `UUID`            | `PRIMARY KEY, FOREIGN KEY`| References `staff_access(id)`     |
| ⚡ `is_active`       | `BOOLEAN`         | `DEFAULT TRUE`    | FALSE once HR has removed it              |
| 📅 `started_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | When the checklist started                |
| 📅 `finished_at`     | `TIMESTAMP`       | `NULL`            | When the last step was ticked             |

---

### `staff_onboarding_ticks`
*The steps that are done.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `staff_id`, `step_id` | `UUID`        | `PRIMARY KEY, FOREIGN KEY`| Reference `staff_onboarding` and `staff_onboarding_steps` |
| 👤 `done_by`         | `UUID`            | `FOREIGN KEY, NULL`| References `staff_access(id)`; empty when VOCHE ticked it |
| 📅 `done_at`         | `TIMESTAMP`       | `DEFAULT NOW()`   | When                                      |

---

### `staff_leaving`
*Someone who leaves. It starts by itself 30 days before the end date in `staff_profiles`, which is their last day.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `staff_id`        | `UUID`            | `PRIMARY KEY, FOREIGN KEY`| References `staff_access(id)`     |
| 📅 `started_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | When it started                           |
| 📅 `stopped_at`      | `TIMESTAMP`       | `NULL`            | They stay after all, or for longer. The row is removed 30 days later |
| 📅 `access_ended_at` | `TIMESTAMP`       | `NULL`            | When VOCHE switched their access off      |
| 📝 `handover`, `handover_at` | `VARCHAR(5000)`, `TIMESTAMP` | `NULL` | What their lead needs to know, and when it was written |
| 📝 `survey`, `survey_at` | `JSONB`, `TIMESTAMP` | `NULL`     | The exit survey. Only HR reads it         |
| 👥 `show_as_alumni`  | `BOOLEAN`         | `DEFAULT FALSE`   | They agree to be in the alumni list       |
| 🔗 `contact`         | `VARCHAR(255)`    | `NULL`            | How to reach them afterwards              |
| 📄 `certificate`, `certificate_at`, `certificate_by` | `BYTEA`, `TIMESTAMP`, `UUID` | `NULL` | The PDF, when it was made and by whom |

---

### `staff_leaving_ticks`
*The leaving steps that someone ticked. The others VOCHE sees by itself; all of them are in `staff_leaving_service.py`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `staff_id`, `step` | `UUID`, `VARCHAR(20)` | `PRIMARY KEY` | References `staff_leaving(staff_id)`; `handover`, `files`, `survey`, `handover_checked`, `certificate`, `slack` or `drive` |
| 👤 `done_by`         | `UUID`            | `FOREIGN KEY, NULL`| References `staff_access(id)`; empty for a VOCHE admin with their own account |
| 📅 `done_at`         | `TIMESTAMP`       | `DEFAULT NOW()`   | When                                      |

---

### `staff_news`
*News for the staff. A welcome post appears by itself when someone new starts. Who posts and reads what: `staff_news_service.py`. What someone has read is in `staff_logins.news_seen_at`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 🏢 `org_id`           | `UUID`            | `FOREIGN KEY, NULL` | References `organizations(org_id)`: who reads it. Empty: everyone |
| 👥 `department_id`    | `UUID`            | `FOREIGN KEY, NULL` | References `staff_departments(id)`: only this department of the body |
| 👤 `about_id`         | `UUID`            | `UNIQUE, FOREIGN KEY, NULL` | References `staff_access(id)`: the new colleague of a welcome post |
| 📝 `title`, `text`    | `VARCHAR(200)`, `VARCHAR(5000)` | `NULL`            | Always there, except on a welcome post    |
| 🔗 `link`             | `VARCHAR(500)`    | `NULL`            | More to read                              |
| 📌 `is_pinned`        | `BOOLEAN`         | `DEFAULT FALSE`   | Stays on top                              |
| 👤 `author_id`        | `UUID`            | `FOREIGN KEY, NULL` | References `staff_access(id)`; empty for a VOCHE admin with their own account |
| 📅 `created_at`, `edited_at` | `TIMESTAMP`       | `DEFAULT NOW()`, `NULL` | When it was posted, and last changed      |
| 📅 `removed_at`       | `TIMESTAMP`       | `NULL`            | Only for a welcome post, so that it doesn't come back |

---

### `staff_calendar`
*The calendar of the staff. Who adds and sees what: `staff_calendar_service.py`. The due dates of tasks are on the calendar too, but they stay in `staff_tasks`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 🏷️ `kind`             | `VARCHAR(20)`     | `NOT NULL`        | `meeting`, `deadline`, `event`, `day_off`, `away` |
| 🏢 `org_id`           | `UUID`            | `FOREIGN KEY, NULL` | References `organizations(org_id)`: who sees it. Empty: everyone |
| 👥 `department_id`    | `UUID`            | `FOREIGN KEY, NULL` | References `staff_departments(id)`: only this department of the body |
| 👤 `staff_id`         | `UUID`            | `FOREIGN KEY, NULL` | References `staff_access(id)`: who is away. Never why |
| 📝 `title`, `text`, `link` | `VARCHAR(200)`, `VARCHAR(2000)`, `VARCHAR(500)` | `NULL` | There is always a title, except when someone is away |
| 📅 `starts_on`, `ends_on` | `DATE`            | `NOT NULL`        | The first one, if it repeats              |
| 🕐 `start_time`, `end_time`, `time_zone` | `TIME`, `TIME`, `VARCHAR(60)` | `NULL` | Only for a meeting, on the clock where it was planned |
| 🔁 `repeats`, `repeats_until` | `VARCHAR(20)`, `DATE` | `NULL`       | `week`, `two_weeks`, `month` (such as every second Tuesday) |
| 📅 `skipped`          | `DATE[]`          | `DEFAULT '{}'`    | Days removed from a repeated one          |
| 👤 `author_id`        | `UUID`            | `FOREIGN KEY, NULL` | References `staff_access(id)`; empty for a VOCHE admin with their own account |
| 📅 `created_at`, `edited_at` | `TIMESTAMP`       | `DEFAULT NOW()`, `NULL` | When it was added, and last changed       |

---

### `staff_links`
*The handbook and the links of the staff. Who adds and sees what: `staff_link_service.py`. VOCHE only keeps the link: Google Drive and Slack decide who can open it.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 🏷️ `kind`             | `VARCHAR(20)`     | `NOT NULL`        | `policy` (also the handbook), `course` (also under Learning), `report`, `template`, `drive`, `slack`, `other` |
| 🏢 `org_id`           | `UUID`            | `FOREIGN KEY, NULL` | References `organizations(org_id)`: who sees it. Empty: everyone |
| 👥 `department_id`    | `UUID`            | `FOREIGN KEY, NULL` | References `staff_departments(id)`: only this department of the body |
| 📝 `title`, `text`, `link` | `VARCHAR(200)`, `VARCHAR(500)`, `VARCHAR(500)` | `NOT NULL`, `NULL`, `NOT NULL` | What it is, a few words about it, and where it is |
| 🔢 `version`, `dated` | `VARCHAR(50)`, `DATE` | `NULL`        | Only the handbook and the policies, which always have a date |
| 📅 `created_at`, `edited_at` | `TIMESTAMP`       | `DEFAULT NOW()`, `NULL` | When it was added, and last changed      |

---

### `staff_funding_calls`
*The fundraising list: the calls for proposals each body looks at. Who sees and changes them: `staff_funding_service.py`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 🏢 `org_id`           | `UUID`            | `FOREIGN KEY, NOT NULL` | References `organizations(org_id)`: the body that goes for it, and sees it |
| 🚦 `stage`            | `VARCHAR(30)`     | `DEFAULT 'available'` | `forthcoming`, `available`, `pursuing_coordinator`, `coordinator_found`, `in_consortium`, `writing`, `submitted`, `awarded`, `unsuccessful`, `no_go` |
| 📝 `funder`, `title`, `call_ref` | `VARCHAR(200)`, `VARCHAR(300)`, `VARCHAR(120)` | `NOT NULL`, `NOT NULL`, `NULL` | Who gives the money, and the title and ID of their call |
| ⏰ `deadline`, `second_deadline` | `DATE` | `NULL`           | The second one is later: only if there is a first stage |
| 💶 `budget`, `coordinator`, `partners`, `work_packages`, `notes` | `VARCHAR` | `NULL` | In words, as the team writes them |
| 🔗 `link`, `proposal_link` | `VARCHAR(2000)` | `NULL`         | The call at the funder, and our proposal, such as in Google Drive |
| 👤 `author_id`        | `UUID`            | `FOREIGN KEY, NULL` | References `staff_access(id)`. Empty: the IT department, or someone who is gone |
| 📅 `created_at`, `edited_at` | `TIMESTAMP`       | `DEFAULT NOW()`, `NULL` | When it was added, and last changed      |

---

### `staff_funding_people`
*The focal points of a call: who looks after it, and hears of its deadlines.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `call_id`, `staff_id` | `UUID`         | `PRIMARY KEY, FOREIGN KEY` | References `staff_funding_calls(id)` and `staff_access(id)` |

---

### `staff_meetings`
*The meeting notes of the staff. Who reads and writes them: `staff_meeting_service.py`. Their action items are in `staff_tasks`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 🏢 `org_id`           | `UUID`            | `FOREIGN KEY, NULL` | References `organizations(org_id)`: who reads them. Empty: everyone |
| 👥 `department_id`    | `UUID`            | `FOREIGN KEY, NULL` | References `staff_departments(id)`: only this department of the body |
| 📅 `calendar_id`, `held_on` | `UUID`, `DATE` | `UNIQUE, FOREIGN KEY, NULL`, `NOT NULL` | Which day of which meeting in `staff_calendar`. Empty: it isn't on the calendar |
| 📝 `title`, `link`, `agenda`, `minutes`, `decisions` | `VARCHAR` | Only `title` is `NOT NULL` | `minutes` up to 20,000 characters |
| 👤 `guests`           | `VARCHAR(500)`    | `NULL`            | Who else was there, in words              |
| 🔢 `version`          | `INTEGER`         | `DEFAULT 1`       | Goes up with each change, so that two people don't overwrite each other |
| 👤 `author_id`, `edited_by` | `UUID`      | `FOREIGN KEY, NULL` | Reference `staff_access(id)`. Empty: the IT department, or someone who is gone |
| 📅 `created_at`, `edited_at` | `TIMESTAMP`       | `DEFAULT NOW()`, `NULL` | When they were written, and last changed |

---

### `staff_meeting_people`
*Who was there.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `meeting_id`, `staff_id` | `UUID`      | `PRIMARY KEY, FOREIGN KEY` | References `staff_meetings(id)` and `staff_access(id)` |

---

### `staff_projects`
*The projects of the staff: how far each one is, and whether it goes well. Who sees and changes them: `staff_project_service.py`. Their tasks are in `staff_tasks`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 🏢 `org_id`           | `UUID`            | `FOREIGN KEY, NULL` | References `organizations(org_id)`: whose it is. Empty: of all bodies together |
| 👥 `department_id`    | `UUID`            | `FOREIGN KEY, NULL` | References `staff_departments(id)`: which one runs it. The whole body sees it |
| 📝 `title`, `details`, `link` | `VARCHAR` | Only `title` is `NOT NULL` | `details`: what it should achieve       |
| 📅 `deadline`         | `DATE`            | `NULL`            |                                           |
| 🚦 `stage`            | `VARCHAR(20)`     | `DEFAULT 'planned'` | `planned`, `running`, `on_hold`, `finished`, `stopped` |
| 🟢 `health`           | `VARCHAR(10)`     | `DEFAULT 'green'` | `green` (on track), `amber` (needs attention), `red` (needs help) |
| 👤 `author_id`        | `UUID`            | `FOREIGN KEY, NULL` | References `staff_access(id)`. Empty: the IT department, or someone who is gone |
| 📅 `created_at`, `edited_at` | `TIMESTAMP` | `DEFAULT NOW()`, `NULL` | When it was started here, and last changed. An update doesn't count as a change |

---

### `staff_project_people`
*Who works on a project, and who leads it.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `project_id`, `staff_id` | `UUID`      | `PRIMARY KEY, FOREIGN KEY` | References `staff_projects(id)` and `staff_access(id)` |
| 👤 `leads`            | `BOOLEAN`         | `DEFAULT FALSE`   | At least one of them, when it is saved    |

---

### `staff_project_updates`
*How a project was going, each time someone said so.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 📁 `project_id`       | `UUID`            | `FOREIGN KEY, NOT NULL` | References `staff_projects(id)`     |
| 👤 `author_id`        | `UUID`            | `FOREIGN KEY, NULL` | References `staff_access(id)`           |
| 🚦 `stage`, `health`  | `VARCHAR`         | `NULL`            | As in `staff_projects`. Both empty: something else changed, such as the deadline, and `text` says what |
| 📝 `text`             | `VARCHAR(2000)`   | `NULL`            | Needed when it isn't green                |
| 📅 `created_at`       | `TIMESTAMP`       | `DEFAULT CLOCK_TIMESTAMP()` |                                 |

---

### `staff_board_items`
*The board room: papers, minutes and resolutions. Only for those with a place on the board (`staff_access.board`), see `staff_board_service.py`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 🏷️ `kind`             | `VARCHAR(20)`     | `NOT NULL`        | `paper`, `minutes`, `resolution`          |
| 📝 `title`            | `VARCHAR(200)`    | `NOT NULL`        |                                           |
| 📅 `dated`            | `DATE`            | `NOT NULL`        | The day of the meeting, or of the decision |
| 📝 `text`, `link`     | `VARCHAR`         | One of the two    | The file itself stays in Google Drive     |
| ⚖️ `outcome`          | `VARCHAR(20)`     | `NULL`            | `proposed`, `adopted`, `rejected`. Only for a resolution |
| 👤 `author_id`        | `UUID`            | `FOREIGN KEY, NULL` | References `staff_access(id)`. Empty: someone who is gone |
| 📅 `created_at`, `edited_at` | `TIMESTAMP` | `DEFAULT NOW()`, `NULL` | When it was added, and last changed |

---

### `staff_polls`
*Short polls from HR and management. Who sees the answers, and when: `staff_poll_service.py`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 🏢 `org_id`, `department_id` | `UUID`     | `FOREIGN KEY, NULL` | Who is asked. Both empty: everyone      |
| 📝 `title`, `text`    | `VARCHAR`         | Only `title` is `NOT NULL` | `text`: why they ask             |
| ❓ `questions`        | `JSONB`           | `NOT NULL`        | A list of `{kind, question, choices}`. `kind`: `choice`, `rating` (1 to 5) or `text`. They never change |
| 🙈 `anonymous`        | `BOOLEAN`         | `NOT NULL`        | The answers are kept without a name       |
| 📅 `closes_on`        | `DATE`            | `NOT NULL`        | The last day to answer                    |
| 📅 `closed_at`        | `TIMESTAMP`       | `NULL`            | Someone closed it before that             |
| 👤 `author_id`        | `UUID`            | `FOREIGN KEY, NULL` | References `staff_access(id)`           |
| 📅 `created_at`       | `TIMESTAMP`       | `DEFAULT NOW()`   |                                           |

---

### `staff_poll_people`
*Who has answered a poll, so that nobody answers twice. Not what, and not when.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `poll_id`, `staff_id` | `UUID`         | `PRIMARY KEY, FOREIGN KEY` | References `staff_polls(id)` and `staff_access(id)` |

---

### `staff_poll_answers`
*What was answered. There is no time on purpose: with one, the answers to an anonymous poll could be matched to people.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 📊 `poll_id`          | `UUID`            | `FOREIGN KEY, NOT NULL` | References `staff_polls(id)`        |
| 👤 `staff_id`         | `UUID`            | `FOREIGN KEY, NULL` | References `staff_access(id)`. Always empty in an anonymous poll |
| 💬 `answers`          | `JSONB`           | `NOT NULL`        | One for each question, in the same order: the number of the choice (from 0), 1 to 5, a text, or `null` |

---

### `staff_learning`
*What people have finished: a learning goal of their agreement, a course, or a training of their own. The person writes it; their lead, HR and management read it.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`               | `UUID`            | `PRIMARY KEY`     | Unique identifier                         |
| 👤 `staff_id`         | `UUID`            | `FOREIGN KEY, NOT NULL` | References `staff_access(id)`       |
| 🎯 `agreement_id`, `goal` | `UUID`, `SMALLINT` | `FOREIGN KEY, UNIQUE, NULL` | Which goal of which `staff_agreements(id)`, from 0. Each one once |
| 🎓 `course_id`        | `UUID`            | `FOREIGN KEY, NULL` | References `staff_links(id)`. Empty once the course is off the list |
| 📝 `title`            | `VARCHAR`         | `NOT NULL`        | As the goal or the course was called then |
| 📅 `finished_on`      | `DATE`            | `NOT NULL`        |                                           |
| 📝 `text`, `link`     | `VARCHAR`         | `NULL`            | What they take from it, and a certificate |
| 📅 `created_at`       | `TIMESTAMP`       | `DEFAULT NOW()`   |                                           |

---

### `staff_emails`
*The morning email to the staff: what someone chose, and what they have been told. Without a row: every working day, about everything. What is in it and when it goes out: `staff_email_service.py`.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `login_id`         | `UUID`            | `PRIMARY KEY, FOREIGN KEY` | References `staff_logins(id)`    |
| 🔁 `how_often`        | `VARCHAR(10)`     | `DEFAULT 'daily'` | `daily` (working days), `weekly` (Mondays), `never` |
| 🚫 `left_out`         | `TEXT[]`          | `DEFAULT '{}'`    | What they don't want to hear about: `tasks`, `lists` (agreements, polls, onboarding, leaving), `calendar`, `news` (also the board room) |
| 📨 `told`             | `JSONB`           | `DEFAULT '{}'`    | What still waits and was in an email, with the day of that email. No texts, only what it was about |
| 📅 `checked_on`       | `DATE`            | `NULL`            | The last morning VOCHE looked if there was something to say |

---

### `working_groups`
*Collaborative research and advocacy groups.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `group_id`        | `UUID`            | `PRIMARY KEY`     | Working group identifier                  |
| 📛 `name`            | `VARCHAR(255)`    | `NOT NULL`        | Working group name                        |
| 🏢 `organization_id` | `UUID`            | `FOREIGN KEY, NULL`| References `organizations(org_id)`       |
| 📝 `description`     | `TEXT`            | `NULL`            | Group description and goals               |
| 🏷️ `type`            | `VARCHAR(50)`     | `NOT NULL`        | `research`, `advocacy`, `patient_support` |
| 🔒 `privacy_level`   | `VARCHAR(50)`     | `DEFAULT 'public'`| `public`, `private`, `invitation_only`    |
| 👥 `member_count`    | `INTEGER`         | `DEFAULT 0`       | Total members                             |
| ✅ `is_active`       | `BOOLEAN`         | `DEFAULT TRUE`    | Group active status                       |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Group creation timestamp                  |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last activity timestamp                   |

**Indexes:**
- `idx_working_groups_organization_id` on `organization_id`
- `idx_working_groups_type` on `type`

**Constraints:**
- `CHECK (type IN ('research', 'advocacy', 'patient_support'))`
- `CHECK (privacy_level IN ('public', 'private', 'invitation_only'))`

---

### `organization_members`
*User membership in organizations.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`              | `UUID`            | `PRIMARY KEY`     | Membership record identifier              |
| 🏢 `org_id`          | `UUID`            | `FOREIGN KEY, NOT NULL`| References `organizations(org_id)` ON DELETE CASCADE|
| 👤 `user_id`         | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE CASCADE|
| 🎭 `role`            | `VARCHAR(50)`     | `DEFAULT 'member'`| `admin`, `moderator`, `member`            |
| 📊 `status`          | `VARCHAR(50)`     | `DEFAULT 'pending'`| `pending`, `approved`, `rejected`        |
| 📅 `joined_at`       | `TIMESTAMP`       | `DEFAULT NOW()`   | Membership start timestamp                |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

**Indexes:**
- `idx_organization_members_org_id` on `org_id`
- `idx_organization_members_user_id` on `user_id`
- `unique_org_user_membership` UNIQUE(`org_id`, `user_id`)

---

### `working_group_members`
*User membership in working groups.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `id`              | `UUID`            | `PRIMARY KEY`     | Membership record identifier              |
| 🔬 `group_id`        | `UUID`            | `FOREIGN KEY, NOT NULL`| References `working_groups(group_id)` ON DELETE CASCADE|
| 👤 `user_id`         | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE CASCADE|
| 🎭 `role`            | `VARCHAR(50)`     | `DEFAULT 'member'`| `admin`, `moderator`, `member`            |
| 📊 `status`          | `VARCHAR(50)`     | `DEFAULT 'approved'`| `pending`, `approved`, `rejected`       |
| 📅 `joined_at`       | `TIMESTAMP`       | `DEFAULT NOW()`   | Membership start timestamp                |

**Indexes:**
- `idx_working_group_members_group_id` on `group_id`
- `idx_working_group_members_user_id` on `user_id`
- `unique_group_user_membership` UNIQUE(`group_id`, `user_id`)

---

## 5. Events & Resources

### `events`
*Educational events, webinars, and conferences.*

| Field                  | Type              | Constraints       | Notes                                     |
| :--------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `event_id`          | `UUID`            | `PRIMARY KEY`     | Event identifier                          |
| 📌 `title`             | `VARCHAR(500)`    | `NOT NULL`        | Event title                               |
| 📝 `description`       | `TEXT`            | `NOT NULL`        | Event description and agenda              |
| 📅 `event_date`        | `DATE`            | `NOT NULL`        | Event date                                |
| 🕒 `event_time`        | `TIME`            | `NOT NULL`        | Event start time                          |
| 🌍 `timezone`          | `VARCHAR(50)`     | `DEFAULT 'UTC'`   | Event timezone                            |
| 🏷️ `type`              | `VARCHAR(50)`     | `NOT NULL`        | `webinar`, `conference`, `training`, `roundtable`|
| 🏢 `organizer`         | `VARCHAR(255)`    | `NOT NULL`        | Organizing entity                         |
| 🌐 `location`          | `VARCHAR(255)`    | `NULL`            | Physical location or "Virtual"            |
| 🔗 `virtual_link`      | `VARCHAR(500)`    | `NULL`            | Virtual meeting link                      |
| 👥 `participants`      | `INTEGER`         | `DEFAULT 0`       | Current registrations                     |
| 🎯 `max_participants`  | `INTEGER`         | `NULL`            | Maximum capacity                          |
| ⏰ `registration_deadline`| `TIMESTAMP`    | `NULL`            | Last date to register                     |
| 📊 `status`            | `VARCHAR(50)`     | `DEFAULT 'upcoming'`| `upcoming`, `ongoing`, `completed`, `cancelled`|
| 🏷️ `tags`              | `JSONB`           | `DEFAULT '[]'`    | Event tags/topics                         |
| 🖼️ `banner_image`      | `VARCHAR(255)`    | `NULL`            | Event banner URL                          |
| 📅 `created_at`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Event creation timestamp                  |
| 🔄 `updated_at`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

**Indexes:**
- `idx_events_event_date` on `event_date`
- `idx_events_type` on `type`
- `idx_events_status` on `status`

**Constraints:**
- `CHECK (type IN ('webinar', 'conference', 'training', 'roundtable'))`
- `CHECK (status IN ('upcoming', 'ongoing', 'completed', 'cancelled'))`

---

### `event_registrations`
*User registrations for events.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `registration_id` | `UUID`            | `PRIMARY KEY`     | Registration identifier                   |
| 📅 `event_id`        | `UUID`            | `FOREIGN KEY, NOT NULL`| References `events(event_id)` ON DELETE CASCADE|
| 👤 `user_id`         | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE CASCADE|
| 📊 `status`          | `VARCHAR(50)`     | `DEFAULT 'registered'`| `registered`, `attended`, `no_show`, `cancelled`|
| ✅ `confirmation_sent`| `BOOLEAN`        | `DEFAULT FALSE`   | Confirmation email sent                   |
| 📅 `registered_at`   | `TIMESTAMP`       | `DEFAULT NOW()`   | Registration timestamp                    |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

**Indexes:**
- `idx_event_registrations_event_id` on `event_id`
- `idx_event_registrations_user_id` on `user_id`
- `unique_event_user_registration` UNIQUE(`event_id`, `user_id`)

**Constraints:**
- `CHECK (status IN ('registered', 'attended', 'no_show', 'cancelled'))`

---

### `resources`
*Educational materials and toolkits.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `resource_id`     | `UUID`            | `PRIMARY KEY`     | Resource identifier                       |
| 📌 `title`           | `VARCHAR(500)`    | `NOT NULL`        | Resource title                            |
| 🏷️ `type`            | `VARCHAR(50)`     | `NOT NULL`        | `video`, `document`, `toolkit`, `course`  |
| 📚 `category`        | `VARCHAR(100)`    | `NOT NULL`        | Resource category/topic                   |
| 📝 `description`     | `TEXT`            | `NOT NULL`        | Resource description                      |
| 🔗 `url`             | `VARCHAR(500)`    | `NULL`            | External URL or file path                 |
| ⏱️ `duration`        | `VARCHAR(50)`     | `NULL`            | Duration (for videos) or page count       |
| 🗣️ `language`        | `VARCHAR(10)`     | `DEFAULT 'en'`    | Resource language (ISO 639-1)             |
| 📥 `downloads`       | `INTEGER`         | `DEFAULT 0`       | Total downloads                           |
| ⭐ `rating`          | `DECIMAL(3,2)`    | `DEFAULT 0.00`    | Average rating (0.00-5.00)                |
| 🏆 `featured`        | `BOOLEAN`         | `DEFAULT FALSE`   | Featured resource flag                    |
| 🔒 `requires_auth`   | `BOOLEAN`         | `DEFAULT FALSE`   | Authentication required                   |
| 👤 `author`          | `VARCHAR(255)`    | `NULL`            | Author or source organization             |
| 🏢 `organization_id` | `UUID`            | `FOREIGN KEY, NULL`| References `organizations(org_id)`       |
| 🏷️ `tags`            | `JSONB`           | `DEFAULT '[]'`    | Resource tags                             |
| 📅 `published_date`  | `DATE`            | `NULL`            | Publication date                          |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Record creation timestamp                 |
| 🔄 `updated_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

**Indexes:**
- `idx_resources_type` on `type`
- `idx_resources_category` on `category`
- `idx_resources_language` on `language`
- `idx_resources_featured` on `featured`

**Constraints:**
- `CHECK (type IN ('video', 'document', 'toolkit', 'course'))`
- `CHECK (rating >= 0 AND rating <= 5)`

---

### `resource_ratings`
*User ratings and reviews for resources.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `rating_id`       | `UUID`            | `PRIMARY KEY`     | Rating identifier                         |
| 📚 `resource_id`     | `UUID`            | `FOREIGN KEY, NOT NULL`| References `resources(resource_id)` ON DELETE CASCADE|
| 👤 `user_id`         | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE CASCADE|
| ⭐ `rating`          | `INTEGER`         | `NOT NULL`        | Rating (1-5 stars)                        |
| 📝 `review`          | `TEXT`            | `NULL`            | Optional text review                      |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Rating creation timestamp                 |

**Indexes:**
- `idx_resource_ratings_resource_id` on `resource_id`
- `idx_resource_ratings_user_id` on `user_id`
- `unique_resource_user_rating` UNIQUE(`resource_id`, `user_id`) - one rating per user per resource

**Constraints:**
- `CHECK (rating >= 1 AND rating <= 5)`

---

## 6. Surveys & Research

### `surveys`
*Research surveys and feedback instruments.*

| Field                  | Type              | Constraints       | Notes                                     |
| :--------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `survey_id`         | `UUID`            | `PRIMARY KEY`     | Survey identifier                         |
| 📌 `title`             | `VARCHAR(500)`    | `NOT NULL`        | Survey title                              |
| 📝 `description`       | `TEXT`            | `NOT NULL`        | Survey description and purpose            |
| 📜 `consent_text`      | `TEXT`            | `NULL`            | Required consent statement                |
| 🎯 `target_audience`   | `JSONB`           | `DEFAULT '[]'`    | Target user types/roles                   |
| ⏱️ `estimated_time`    | `VARCHAR(50)`     | `NULL`            | Estimated completion time                 |
| 📊 `status`            | `VARCHAR(50)`     | `DEFAULT 'draft'` | `draft`, `active`, `closed`               |
| 🎁 `incentive`         | `TEXT`            | `NULL`            | Incentive description (if any)            |
| 📅 `published_date`    | `DATE`            | `NULL`            | Survey publication date                   |
| 📅 `closing_date`      | `DATE`            | `NULL`            | Survey closing date                       |
| 📅 `created_at`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Survey creation timestamp                 |
| 🔄 `updated_at`        | `TIMESTAMP`       | `DEFAULT NOW()`   | Last update timestamp                     |

**Indexes:**
- `idx_surveys_status` on `status`

**Constraints:**
- `CHECK (status IN ('draft', 'active', 'closed'))`

---

### `survey_questions`
*Individual questions within surveys.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `question_id`     | `UUID`            | `PRIMARY KEY`     | Question identifier                       |
| 📊 `survey_id`       | `UUID`            | `FOREIGN KEY, NOT NULL`| References `surveys(survey_id)` ON DELETE CASCADE|
| 📝 `question_text`   | `TEXT`            | `NOT NULL`        | Question text                             |
| 🏷️ `question_type`   | `VARCHAR(50)`     | `NOT NULL`        | `multiple_choice`, `scale`, `open_text`, `yes_no`|
| 🔢 `order_position`  | `INTEGER`         | `NOT NULL`        | Question order in survey                  |
| ✅ `required`        | `BOOLEAN`         | `DEFAULT FALSE`   | Is question required                      |
| 📋 `options`         | `JSONB`           | `NULL`            | Options for multiple choice (array)       |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Question creation timestamp               |

**Indexes:**
- `idx_survey_questions_survey_id` on `survey_id`
- `idx_survey_questions_order` on `survey_id`, `order_position`

**Constraints:**
- `CHECK (question_type IN ('multiple_choice', 'scale', 'open_text', 'yes_no'))`

---

### `survey_responses`
*User responses to surveys.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `response_id`     | `UUID`            | `PRIMARY KEY`     | Response identifier                       |
| 📊 `survey_id`       | `UUID`            | `FOREIGN KEY, NOT NULL`| References `surveys(survey_id)` ON DELETE CASCADE|
| 👤 `user_id`         | `UUID`            | `FOREIGN KEY, NULL`| References `users(id)` (NULL if anonymous)|
| ❓ `question_id`     | `UUID`            | `FOREIGN KEY, NOT NULL`| References `survey_questions(question_id)`|
| 💬 `answer`          | `JSONB`           | `NOT NULL`        | Answer data (flexible format)             |
| 🔒 `is_anonymous`    | `BOOLEAN`         | `DEFAULT FALSE`   | Response anonymity flag                   |
| 📅 `submitted_at`    | `TIMESTAMP`       | `DEFAULT NOW()`   | Response submission timestamp             |

**Indexes:**
- `idx_survey_responses_survey_id` on `survey_id`
- `idx_survey_responses_user_id` on `user_id`
- `idx_survey_responses_question_id` on `question_id`

---

### `survey_completions`
*Tracks overall survey completion per user.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `completion_id`   | `UUID`            | `PRIMARY KEY`     | Completion identifier                     |
| 📊 `survey_id`       | `UUID`            | `FOREIGN KEY, NOT NULL`| References `surveys(survey_id)` ON DELETE CASCADE|
| 👤 `user_id`         | `UUID`            | `FOREIGN KEY, NULL`| References `users(id)` (NULL if anonymous)|
| 🔒 `is_anonymous`    | `BOOLEAN`         | `DEFAULT FALSE`   | Completion anonymity flag                 |
| 📅 `submitted_at`    | `TIMESTAMP`       | `DEFAULT NOW()`   | Completion timestamp                      |

**Indexes:**
- `idx_survey_completions_survey_id` on `survey_id`
- `idx_survey_completions_user_id` on `user_id`

**Constraints:**
- `UNIQUE(survey_id, user_id)` - Prevent duplicate completions for non-anonymous users

---

## 7. System & Engagement

### `notifications`
*User notification inbox.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `notification_id` | `UUID`            | `PRIMARY KEY`     | Notification identifier                   |
| 👤 `user_id`         | `UUID`            | `FOREIGN KEY, NOT NULL`| References `users(id)` ON DELETE CASCADE|
| 🏷️ `type`            | `VARCHAR(50)`     | `NOT NULL`        | `trial`, `community`, `event`, `system`   |
| 📌 `title`           | `VARCHAR(255)`    | `NOT NULL`        | Notification title                        |
| 📝 `message`         | `TEXT`            | `NOT NULL`        | Notification message content              |
| 🔗 `link`            | `VARCHAR(500)`    | `NULL`            | Related page URL                          |
| ✅ `read`            | `BOOLEAN`         | `DEFAULT FALSE`   | Read status                               |
| ⏰ `expires_at`      | `TIMESTAMP`       | `NULL`            | Optional expiration timestamp             |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Notification creation timestamp           |

**Indexes:**
- `idx_notifications_user_id` on `user_id`
- `idx_notifications_read` on `user_id`, `read`
- `idx_notifications_created_at` on `created_at` DESC

**Constraints:**
- `CHECK (type IN ('trial', 'community', 'event', 'system'))`

---

### `user_activity_log`
*Audit trail and analytics tracking.*

| Field                | Type              | Constraints       | Notes                                     |
| :------------------- | :---------------- | :---------------- | :---------------------------------------- |
| 🔑 `activity_id`     | `UUID`            | `PRIMARY KEY`     | Activity identifier                       |
| 👤 `user_id`         | `UUID`            | `FOREIGN KEY, NULL`| References `users(id)` (NULL for anonymous)|
| 🎬 `action`          | `VARCHAR(100)`    | `NOT NULL`        | Action performed (e.g., `search_trial`, `view_resource`)|
| 🏷️ `entity_type`     | `VARCHAR(50)`     | `NULL`            | Type of entity acted upon                 |
| 🎯 `entity_id`       | `UUID`            | `NULL`            | ID of entity acted upon                   |
| 📦 `metadata`        | `JSONB`           | `DEFAULT '{}'`    | Additional context (e.g., search query)   |
| 🌐 `ip_address`      | `VARCHAR(50)`     | `NULL`            | User IP address (privacy considerations)  |
| 🖥️ `user_agent`      | `TEXT`            | `NULL`            | Browser/device information                |
| 📅 `created_at`      | `TIMESTAMP`       | `DEFAULT NOW()`   | Activity timestamp                        |

**Indexes:**
- `idx_user_activity_log_user_id` on `user_id`
- `idx_user_activity_log_action` on `action`
- `idx_user_activity_log_created_at` on `created_at` (for time-series queries)

**Note:** Consider data retention policies and GDPR compliance for activity logs.

---

## 📊 Database Relationships Summary

```
users (1) ←→ (1) user_profiles
users (1) ←→ (N) trial_saves
users (1) ←→ (N) trial_alerts
users (1) ←→ (N) forum_posts
users (1) ←→ (N) comments
users (1) ←→ (N) notifications
users (1) ←→ (N) event_registrations
users (1) ←→ (N) resource_ratings
users (1) ←→ (N) survey_responses
users (1) ←→ (N) organization_members
users (1) ←→ (N) working_group_members

clinical_trials (1) ←→ (N) trial_sites
clinical_trials (1) ←→ (N) trial_saves
clinical_trials (1) ←→ (N) trial_alerts

communities (1) ←→ (N) forum_posts
forum_posts (1) ←→ (N) comments

organizations (1) ←→ (N) user_profiles
organizations (1) ←→ (N) working_groups
organizations (1) ←→ (N) resources
organizations (1) ←→ (N) organization_members

working_groups (1) ←→ (N) working_group_members

events (1) ←→ (N) event_registrations

resources (1) ←→ (N) resource_ratings

surveys (1) ←→ (N) survey_questions
surveys (1) ←→ (N) survey_responses
```

---

## 🔒 Security & Compliance Notes

### Data Protection
- **Personally Identifiable Information (PII):** `users.email`, `users.first_name`, `users.last_name`, `user_profiles.license_number`
  - Must be encrypted at rest
  - Access logged via `user_activity_log`
  - GDPR right to deletion must cascade appropriately

### Soft Deletes
- Critical tables use soft deletes (`is_deleted` flag) rather than hard deletes:
  - `forum_posts`
  - `comments`
  - Preserves data integrity and audit trails

### HIPAA Considerations
- No Protected Health Information (PHI) stored directly
- `user_profiles.condition` is self-reported, not diagnostic
- Email communication must use encrypted channels

### Audit Trails
- All tables include `created_at` timestamps
- Sensitive operations logged in `user_activity_log`
- Moderation actions captured in `content_reports`

---

## 🚀 Performance Optimization

### Indexing Strategy
- **Primary Keys:** All tables use UUID PKs with btree indexes
- **Foreign Keys:** Indexed for join performance
- **Full-Text Search:** GIN indexes on `clinical_trials`, `forum_posts` for search
- **Time-Series:** Descending indexes on timestamp fields for "recent items" queries

### Denormalization
- **Counter Caches:** `replies_count`, `upvotes_count`, `member_count` reduce join overhead
  - Updated via triggers or application logic
- **JSONB Fields:** `metadata`, `filter_criteria`, `interests` allow flexible data without schema changes

### Partitioning Considerations (Future)
- `user_activity_log` - partition by date (monthly) for large-scale analytics
- `notifications` - consider archiving read notifications older than 90 days

---

## 🛠️ Migration & Deployment

### Initial Setup
```sql
-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Enable full-text search
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Set timezone
SET timezone = 'UTC';
```

### Migration Strategy
1. **Phase 1:** Core tables (users, user_profiles, clinical_trials)
2. **Phase 2:** Community features (communities, forum_posts, comments)
3. **Phase 3:** Events, resources, organizations
4. **Phase 4:** Surveys, working groups, advanced features

### Seed Data Requirements
- Default communities (HIV Support, General Discussion, etc.)
- Admin user account
- Sample clinical trials for testing
- System notifications configuration

