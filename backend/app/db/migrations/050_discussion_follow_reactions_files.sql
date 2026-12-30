-- Migration 050: Following a discussion, reactions, and files in posts and replies
-- Rules for migrations: README.md in this folder.
--
-- Who follows a discussion. Its writer does without a row here (post_follow_service.py)
CREATE TABLE IF NOT EXISTS post_follows (
    post_id UUID NOT NULL REFERENCES forum_posts(post_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    following BOOLEAN NOT NULL DEFAULT TRUE,  -- FALSE: they stopped. Another reply of theirs doesn't change that
    notification_id UUID REFERENCES notifications(notification_id) ON DELETE SET NULL,  -- the last one about it
    new_replies INTEGER NOT NULL DEFAULT 0,   -- how many replies that one is about
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (post_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_post_follows_user ON post_follows(user_id);
CREATE INDEX IF NOT EXISTS idx_post_follows_notification ON post_follows(notification_id) WHERE notification_id IS NOT NULL;

-- NULL until the reply is published
ALTER TABLE comments ADD COLUMN IF NOT EXISTS followers_told_at TIMESTAMPTZ;
UPDATE comments SET followers_told_at = created_at WHERE followers_told_at IS NULL AND moderation_status <> 'pending';

-- One reaction for each person. likes_count counts all kinds
ALTER TABLE post_likes ADD COLUMN IF NOT EXISTS reaction VARCHAR(20) NOT NULL DEFAULT 'like';
ALTER TABLE comment_likes ADD COLUMN IF NOT EXISTS reaction VARCHAR(20) NOT NULL DEFAULT 'like';
ALTER TABLE post_likes DROP CONSTRAINT IF EXISTS check_post_reaction;
ALTER TABLE post_likes ADD CONSTRAINT check_post_reaction CHECK (reaction IN ('like', 'helpful', 'support', 'thanks'));
ALTER TABLE comment_likes DROP CONSTRAINT IF EXISTS check_comment_reaction;
ALTER TABLE comment_likes ADD CONSTRAINT check_comment_reaction CHECK (reaction IN ('like', 'helpful', 'support', 'thanks'));

-- The files of a post or a reply, in the private storage. They go when it is deleted, or the account of who wrote it
CREATE TABLE IF NOT EXISTS content_files (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    post_id UUID NOT NULL REFERENCES forum_posts(post_id) ON DELETE CASCADE,
    comment_id UUID REFERENCES comments(comment_id) ON DELETE CASCADE,  -- NULL: in the post itself
    file_key VARCHAR(500) NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    content_type VARCHAR(100) NOT NULL,
    file_size INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS idx_content_files_post ON content_files(post_id);
CREATE INDEX IF NOT EXISTS idx_content_files_comment ON content_files(comment_id) WHERE comment_id IS NOT NULL;
