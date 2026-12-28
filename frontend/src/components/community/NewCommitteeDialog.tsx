import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { useCreateCommittee, useCreateGroup } from '../../hooks/useCommunitySpaces';
import type { NewGroup, Space } from '../../services/communitySpaceService';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { SpaceAccessFields } from './SpaceAccessFields';
import { namesAbove, today } from './spaceInfo';

const EMPTY: NewGroup = { name: '', description: '', visibility: 'listed', joining: 'request', due_on: null };

/** A new committee, board or team inside a community, or a new working group inside a community or committee. */
export function NewCommitteeDialog({ space, isGroup, open, onClose }: { space: Space; isGroup: boolean; open: boolean; onClose: () => void }) {
  const [form, setForm] = useState(EMPTY);
  const navigate = useNavigate();
  const createCommittee = useCreateCommittee(space.slug);
  const createGroup = useCreateGroup(space.slug);
  const create = isGroup ? createGroup : createCommittee;
  const ready = form.name.trim().length >= 3 && !!form.description.trim();

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (create.isPending || !ready) return;
    try {
      const { slug } = await create.mutateAsync(form);
      navigate(`/community/${slug}?tab=manage`);
    } catch { /* the hook says what went wrong, and the form stays as it is */ }
  };

  return (
    <Dialog open={open} onOpenChange={next => { if (!next && !create.isPending) onClose(); }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-[560px]">
        <DialogHeader>
          <DialogTitle>New {isGroup ? 'working group' : 'committee'}</DialogTitle>
          <DialogDescription>
            {isGroup
              ? `A small group inside ${space.name} that gets one thing done, with its own members, chat, discussions, events and resources.`
              : `A committee, board or team inside ${space.name}, with its own members, discussions, events and resources.`} You
            become its owner. Later you can choose another owner and leave.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="space-y-2">
            <Label htmlFor="committee-name">Name</Label>
            <Input id="committee-name" required minLength={3} maxLength={100} value={form.name} onChange={e => setForm(old => ({ ...old, name: e.target.value }))} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="committee-description">{isGroup ? 'What it should get done' : 'What it does'}</Label>
            <Textarea id="committee-description" required maxLength={1000} className="min-h-[80px]" value={form.description} onChange={e => setForm(old => ({ ...old, description: e.target.value }))} />
          </div>
          {isGroup && (
            <div className="space-y-2">
              <Label htmlFor="committee-due">Target date (you can leave this empty)</Label>
              <Input id="committee-due" type="date" min={today()} className="w-48" value={form.due_on ?? ''} onChange={e => setForm(old => ({ ...old, due_on: e.target.value || null }))} />
            </div>
          )}
          <SpaceAccessFields
            id="committee" visibility={form.visibility} joining={form.joining} above={namesAbove(space.name, space.parent_name)}
            onChange={access => setForm(old => ({ ...old, ...access }))}
          />
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={onClose} disabled={create.isPending}>Cancel</Button>
            <Button type="submit" className="cursor-pointer gap-2" disabled={create.isPending || !ready}>
              {create.isPending && <Loader2 size={16} className="animate-spin" />}Make the {isGroup ? 'working group' : 'committee'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
