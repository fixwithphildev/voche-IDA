import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { useCreateJoint, useSpaces } from '../../hooks/useCommunitySpaces';
import type { NewJointSpace, Space, SpaceSummary } from '../../services/communitySpaceService';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { SpaceAccessFields } from './SpaceAccessFields';
import { namesAbove } from './spaceInfo';

const EMPTY: NewJointSpace = { name: '', description: '', visibility: 'listed', joining: 'request', partners: [] };
const MOST = 9; // besides the community that starts it

/** Only a community itself can run a joint space, and its name shows on the page of that space */
export const canRunJoint = (space: SpaceSummary) => !space.parent_slug && !space.is_joint && space.visibility !== 'hidden';

/** A new space that this community runs together with others, once they say yes. */
export function NewJointDialog({ space, open, onClose }: { space: Space; open: boolean; onClose: () => void }) {
  const { data = [], isLoading } = useSpaces();
  const [form, setForm] = useState(EMPTY);
  const navigate = useNavigate();
  const create = useCreateJoint(space.slug);
  const others = data.filter(other => canRunJoint(other) && other.slug !== space.slug).sort((one, other) => one.name.localeCompare(other.name));
  const chosen = others.filter(other => form.partners.includes(other.slug));
  const ready = form.name.trim().length >= 3 && !!form.description.trim() && chosen.length > 0;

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
          <DialogTitle>New joint space</DialogTitle>
          <DialogDescription>
            A space that {space.name} runs together with other communities. They all have the same say in it. You become its first owner.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="space-y-2">
            <Label htmlFor="joint-name">Name</Label>
            <Input id="joint-name" required minLength={3} maxLength={100} value={form.name} onChange={e => setForm(old => ({ ...old, name: e.target.value }))} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="joint-description">What it is for</Label>
            <Textarea id="joint-description" required maxLength={1000} className="min-h-[80px]" value={form.description} onChange={e => setForm(old => ({ ...old, description: e.target.value }))} />
          </div>
          <fieldset className="space-y-2" aria-describedby="joint-partners-hint">
            <legend className="text-sm font-medium">Run it together with</legend>
            <p id="joint-partners-hint" className="text-xs text-muted-foreground">
              Their admins get a notification and say yes or no. Until then, only the admins of the new space see that you asked them.
            </p>
            {isLoading ? <p className="text-sm text-muted-foreground">Loading the communities...</p>
              : others.length === 0 ? <p className="text-sm text-muted-foreground">There is no other community yet that you can ask.</p> : (
                <div className="max-h-56 divide-y divide-border overflow-y-auto rounded-lg border border-border">
                  {others.map(other => {
                    const isChosen = form.partners.includes(other.slug);
                    return (
                      <label key={other.slug} className="flex cursor-pointer items-center gap-3 px-3 py-2.5 text-sm hover:bg-muted/50">
                        <input
                          type="checkbox" className="h-4 w-4 shrink-0 cursor-pointer accent-primary-color" checked={isChosen} disabled={!isChosen && form.partners.length >= MOST}
                          onChange={() => setForm(old => ({ ...old, partners: isChosen ? old.partners.filter(slug => slug !== other.slug) : [...old.partners, other.slug] }))}
                        />
                        <span className="min-w-0 break-words">{other.name}</span>
                      </label>
                    );
                  })}
                </div>
              )}
          </fieldset>
          <SpaceAccessFields
            id="joint" visibility={form.visibility} joining={form.joining} canHide={false} above={namesAbove(space.name, ...chosen.map(other => other.name))}
            onChange={access => setForm(old => ({ ...old, ...access }))}
          />
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={onClose} disabled={create.isPending}>Cancel</Button>
            <Button type="submit" className="cursor-pointer gap-2" disabled={create.isPending || !ready}>
              {create.isPending && <Loader2 size={16} className="animate-spin" />}Make the joint space
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
