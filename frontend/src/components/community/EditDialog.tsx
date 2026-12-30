import { useEffect, useState, type FormEvent } from 'react';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { useEditPost, useEditReply } from '../../hooks/useCommunity';
import { useMentions } from '../../hooks/useMentions';
import type { Comment, ForumPost } from '../../types/db';
import { MentionTextarea } from './MentionTextarea';

/** Correct your own post, or with reply: your reply to it. Its files stay as they are. */
export function EditDialog({ post, reply, open, checkedFirst, onClose }: {
  post: ForumPost;
  reply?: Comment | null;
  open: boolean;
  /** Who reads the change of a post before others see it. Nothing when it appears at once. */
  checkedFirst?: string;
  onClose: () => void;
}) {
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const mentions = useMentions();
  const editPost = useEditPost(post.community_id, post.post_id);
  const editReply = useEditReply(post.community_id);
  const pending = editPost.isPending || editReply.isPending;
  const old = reply ?? post;
  // The same limits as on the server
  const problem = !reply && title.trim().length < 5 ? 'The title needs at least 5 letters.'
    : content.trim().length < (reply ? 1 : 10) ? (reply ? 'Write something first.' : 'The text needs at least 10 letters.') : null;
  const isChanged = content !== old.content || (!reply && title !== post.title);

  useEffect(() => {
    if (open) {
      setTitle(post.title);
      setContent(old.content);
      mentions.clear();
    }
  }, [open, reply?.comment_id]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (problem || !isChanged || pending) return;
    const change = { content: content.trim(), mentions: mentions.idsIn(content) };
    if (reply) editReply.mutate({ replyId: reply.comment_id, ...change }, { onSuccess: onClose });
    else editPost.mutate({ title: title.trim(), ...change }, { onSuccess: onClose });
  };

  return (
    <Dialog open={open} onOpenChange={next => { if (!next && !pending) onClose(); }}>
      <DialogContent className="sm:max-w-[560px]">
        <DialogHeader>
          <DialogTitle>{reply ? 'Change your reply' : 'Change your post'}</DialogTitle>
          <DialogDescription>
            {checkedFirst && !reply ? `${checkedFirst} the change first. Until then, others can't see your post.` : 'Everyone who can read it sees that you changed it.'}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          {!reply && (
            <div className="space-y-2">
              <Label htmlFor="edit-title">Title</Label>
              <Input id="edit-title" required maxLength={500} value={title} onChange={e => setTitle(e.target.value)} />
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="edit-content">{reply ? 'Your reply' : 'Your text'}</Label>
            <MentionTextarea
              id="edit-content" communityId={post.community_id} postId={post.post_id} mentions={mentions} className="min-h-[160px]" value={content} onChange={setContent}
            />
          </div>
          <p role="status" className="text-sm text-muted-foreground">{isChanged && problem}</p>
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={onClose} disabled={pending}>Cancel</Button>
            <Button type="submit" className="cursor-pointer" disabled={!!problem || !isChanged || pending}>{pending ? 'Saving...' : 'Save'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
