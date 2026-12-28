import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { useCreateCommittee } from '../../hooks/useCommunitySpaces';
import type { NewCommittee, Space } from '../../services/communitySpaceService';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { SpaceAccessFields } from './SpaceAccessFields';

const EMPTY: NewCommittee = { name: '', description: '', visibility: 'listed', joining: 'request' };

/** A new committee, board or team inside a community. */
export function NewCommitteeDialog({ space, open, onClose }: { space: Space; open: boolean; onClose: () => void }) {
  const [form, setForm] = useState(EMPTY);
  const navigate = useNavigate();
  const create = useCreateCommittee(space.slug);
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
          <DialogTitle>New committee</DialogTitle>
          <DialogDescription>
            A committee, board or team inside {space.name}, with its own members, discussions, events and resources. You
            become its owner. Later you can choose another owner and leave.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="space-y-2">
            <Label htmlFor="committee-name">Name</Label>
            <Input id="committee-name" required minLength={3} maxLength={100} value={form.name} onChange={e => setForm(old => ({ ...old, name: e.target.value }))} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="committee-description">What it does</Label>
            <Textarea id="committee-description" required maxLength={1000} className="min-h-[80px]" value={form.description} onChange={e => setForm(old => ({ ...old, description: e.target.value }))} />
          </div>
          <SpaceAccessFields
            id="committee" visibility={form.visibility} joining={form.joining} parentName={space.name}
            onChange={access => setForm(old => ({ ...old, ...access }))}
          />
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={onClose} disabled={create.isPending}>Cancel</Button>
            <Button type="submit" className="cursor-pointer gap-2" disabled={create.isPending || !ready}>
              {create.isPending && <Loader2 size={16} className="animate-spin" />}Make the committee
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
