import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { useAttachments } from '../../hooks/useAttachments';
import { useCreatePost } from '../../hooks/useCommunity';
import { useMentions } from '../../hooks/useMentions';
import type { PostType } from '../../types/db';
import { WITH_OFFICE } from '../../utils/attachments';
import { AttachFiles } from '../files/AttachFiles';
import { MentionTextarea } from './MentionTextarea';

const TYPES: { id: PostType; name: string }[] = [
  { id: 'question', name: 'Question' },
  { id: 'story', name: 'Story' },
  { id: 'discussion', name: 'Discussion' },
  { id: 'announcement', name: 'Announcement' },
];

/** Write a new post. With more than one community, the writer chooses where it goes. */
export function NewPostDialog({ open, onOpenChange, communities, communityId, canAnnounce = true, canBeNews, checkedFirst, onPosted }: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  communities: { id: string; name: string }[];
  /** The one that is chosen at first */
  communityId: string;
  canAnnounce?: boolean;
  /** They can share an announcement with all of VOCHE afterwards */
  canBeNews?: boolean;
  /** Who reads the post before others can. Nothing when it appears at once. */
  checkedFirst?: string;
  onPosted?: () => void;
}) {
  const [chosen, setChosen] = useState('');
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [type, setType] = useState<PostType | ''>('');
  const mentions = useMentions();
  const attachments = useAttachments(WITH_OFFICE);
  const target = chosen || communityId;
  const createPost = useCreatePost(target);
  const ready = !!(title.trim() && content.trim() && type && target && !attachments.preparing);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!ready || createPost.isPending) return;
    createPost.mutate({ title, content, post_type: type, tags: [], mentions: mentions.idsIn(content), files: attachments.files }, {
      onSuccess: () => {
        onOpenChange(false);
        setChosen(''); setTitle(''); setContent(''); setType(''); mentions.clear(); attachments.clear();
        onPosted?.();
      },
    });
  };

  return (
    <Dialog open={open} onOpenChange={next => { if (!createPost.isPending) onOpenChange(next); }}>
      <DialogContent className="sm:max-w-[525px]">
        <DialogHeader>
          <DialogTitle>Start a new discussion</DialogTitle>
          <DialogDescription>
            Please follow the <Link to="/code-of-conduct" target="_blank" rel="noreferrer" className="text-primary-color underline">Code of Conduct</Link>.
            {checkedFirst && ` ${checkedFirst} every post before others can see it.`}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          {communities.length > 1 && (
            <div className="space-y-2">
              <Label htmlFor="post-community">Community</Label>
              <Select value={target} onValueChange={setChosen}>
                <SelectTrigger id="post-community"><SelectValue placeholder="Choose a community" /></SelectTrigger>
                <SelectContent>{communities.map(c => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
              </Select>
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="post-title">Title</Label>
            <Input id="post-title" value={title} onChange={e => setTitle(e.target.value)} placeholder="What's on your mind?" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="post-type">Type</Label>
            <Select value={type} onValueChange={value => setType(value as PostType)}>
              <SelectTrigger id="post-type" aria-describedby="post-type-hint"><SelectValue placeholder="Choose a type" /></SelectTrigger>
              <SelectContent>
                {TYPES.filter(t => canAnnounce || t.id !== 'announcement').map(t => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}
              </SelectContent>
            </Select>
            <p id="post-type-hint" className="text-sm text-muted-foreground" aria-live="polite">
              {canBeNews && type === 'announcement' && 'To show it in the news on the front page of VOCHE, open it afterwards and share it with all of VOCHE.'}
            </p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="post-content">Your text</Label>
            <MentionTextarea
              id="post-content" communityId={target} mentions={mentions} className="min-h-[120px]" value={content} onChange={setContent}
              placeholder="Share your thoughts or your question..."
            />
          </div>
          <div className="space-y-2">
            <AttachFiles attachments={attachments} disabled={createPost.isPending} describedBy="post-files-hint" />
            <p id="post-files-hint" className="text-sm text-muted-foreground">
              Up to 3 files of 5 MB: PDF, pictures, Word, Excel or PowerPoint. Everyone who can read your post can open them, so never add medical records.
            </p>
          </div>
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={() => onOpenChange(false)} disabled={createPost.isPending}>Cancel</Button>
            <Button type="submit" className="cursor-pointer" disabled={!ready || createPost.isPending}>{createPost.isPending ? 'Posting...' : 'Post'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
