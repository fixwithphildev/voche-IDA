import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Checkbox } from '../../components/ui/checkbox';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { staffService, type NewsAudience, type NewsPost } from '../../services/staffService';
import { useDialogClasses } from '../Admin/adminUtils';
import PickOne from './PickOne';
import { newsFor, STAFF_KEY } from './staffRoles';

const keyOf = (a: NewsAudience) => a.department_id ?? a.org_id ?? 'everyone';

/** Who else, besides those it is for. */
const alsoReads = (a: NewsAudience) =>
  a.department_id ? `The admins and editors of ${a.body_name}, HR, management and the IT department can read it too.`
    : a.org_id ? 'HR, management and the IT department can read it too.' : undefined;

/** Write news, or change it. Who reads it stays the same. */
export default function NewsDialog({ post, audiences, onClose }: { post: NewsPost | null; audiences: NewsAudience[]; onClose: () => void }) {
  const classes = useDialogClasses();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [readBy, setReadBy] = useState(audiences.length === 1 ? keyOf(audiences[0]) : '');
  const [title, setTitle] = useState(post?.title ?? '');
  const [text, setText] = useState(post?.text ?? '');
  const [link, setLink] = useState(post?.link ?? '');
  const [pinned, setPinned] = useState(post?.pinned ?? false);
  const welcome = !!post?.welcome;
  const audience = audiences.find(a => keyOf(a) === readBy);

  const save = useMutation({
    mutationFn: () => {
      const words = { text, link: link.trim() };
      if (post) return staffService.editNews(post.id, welcome ? words : { ...words, title, pinned });
      return staffService.postNews({ ...words, title, pinned, org_id: audience?.org_id ?? null, department_id: audience?.department_id ?? null });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: STAFF_KEY });
      toast.success(post ? 'The post is up to date' : 'It is posted');
      onClose();
    },
    onError: (err) => handleError(err, 'The post could not be saved.'),
  });
  const missing = !welcome && (!title.trim() || !text.trim() || (!post && !audience));
  const submit = (e: FormEvent) => { e.preventDefault(); if (!missing && !save.isPending) save.mutate(); };

  return (
    <Dialog open onOpenChange={open => { if (!open && !save.isPending) onClose(); }}>
      <DialogContent className={`sm:max-w-[560px] max-h-[90vh] overflow-y-auto border shadow-xl ${classes.content}`}>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle className="break-words pr-6">{welcome ? post.title : post ? 'Change the post' : 'Post news'}</DialogTitle>
            <DialogDescription className={classes.muted}>
              {welcome ? 'Their colleagues read this. Only the new colleague and HR can change it.'
                : post ? `For ${newsFor(post, true)}. To post it for others, remove it and post it again.`
                : 'It is there at once for those who read it, with your name.'}
            </DialogDescription>
          </DialogHeader>
          {!post && (
            <PickOne
              id="news-audience" label="For" none="Choose who reads it" value={readBy} onChange={setReadBy}
              options={audiences.map(a => ({ id: keyOf(a), name: a.department_id ? `${a.body_name} · ${a.department_name}` : a.org_id ? `Everyone at ${a.body_name}` : 'Everyone, in every body' }))}
              hint={audience && alsoReads(audience)}
            />
          )}
          {!welcome && (
            <div className="space-y-2">
              <Label htmlFor="news-title">Title</Label>
              <Input id="news-title" value={title} onChange={e => setTitle(e.target.value)} maxLength={200} required autoComplete="off" />
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="news-text">Text</Label>
            <Textarea id="news-text" value={text} onChange={e => setText(e.target.value)} maxLength={5000} rows={welcome ? 4 : 6} required={!welcome} aria-describedby={welcome ? 'news-text-hint' : undefined} />
            {welcome && <p id="news-text-hint" className={`text-sm ${classes.muted}`}>Leave it empty and VOCHE writes it from their job title and department.</p>}
          </div>
          <div className="space-y-2">
            <Label htmlFor="news-link">Link <span className={`font-normal ${classes.muted}`}>(optional)</span></Label>
            <Input id="news-link" type="url" value={link} onChange={e => setLink(e.target.value)} maxLength={500} placeholder="https://" autoComplete="off" />
          </div>
          {!welcome && (
            <label className="flex items-start gap-2.5 text-sm cursor-pointer py-1">
              <Checkbox checked={pinned} onCheckedChange={on => setPinned(on === true)} className="mt-0.5" />
              <span>
                Pin it
                <span className={`block ${classes.muted}`}>It stays on top until you, HR or the IT department unpin it.</span>
              </span>
            </label>
          )}
          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={onClose} disabled={save.isPending}>Cancel</Button>
            <Button type="submit" disabled={missing || save.isPending}>
              {save.isPending && <Loader2 className="animate-spin" />} {post ? 'Save' : 'Post'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
