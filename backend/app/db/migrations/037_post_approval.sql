-- Migration 037: The VOCHE Team checks every new post before it appears
-- Rules for migrations: README.md in this folder.
--
-- Every forum now waits for approval, also the ones that were open. moderation_level stays per forum, so a single
-- forum can be opened again later. A post that only waits for approval is source 'approval' in content_reports:
-- nothing is wrong with it, so it is listed apart from what the automatic checks flagged.
ALTER TABLE communities ALTER COLUMN moderation_level SET DEFAULT 'pre_moderated';
UPDATE communities SET moderation_level = 'pre_moderated' WHERE moderation_level = 'open';

ALTER TABLE content_reports DROP CONSTRAINT IF EXISTS check_report_source;
ALTER TABLE content_reports ADD CONSTRAINT check_report_source CHECK (source IN ('user', 'auto_filter', 'approval'));
UPDATE content_reports SET source = 'approval'
WHERE source = 'auto_filter' AND description = 'Waiting for approval: this community checks every post before it appears';

-- post_count now counts only the posts everyone can see
UPDATE communities c SET post_count = (
    SELECT COUNT(*) FROM forum_posts p
    WHERE p.community_id = c.community_id AND NOT COALESCE(p.is_deleted, FALSE) AND p.moderation_status = 'approved'
);
