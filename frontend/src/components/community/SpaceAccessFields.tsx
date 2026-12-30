import type { SpaceJoining, SpaceVisibility } from '../../services/communitySpaceService';
import { Label } from '../ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { JOINING, VISIBILITIES, whoSees } from './spaceInfo';

/** Who can see a community, committee or working group, and how people join it. A hidden one is always by invitation. */
export function SpaceAccessFields({ id, visibility, joining, above, canHide = true, onChange }: {
  id: string;
  visibility: SpaceVisibility;
  joining: SpaceJoining;
  /** What it is in, or who runs it together */
  above?: string;
  /** A joint space is never hidden: one community could shut the others out */
  canHide?: boolean;
  onChange: (values: { visibility: SpaceVisibility; joining: SpaceJoining }) => void;
}) {
  const hidden = visibility === 'hidden';
  return (
    <div className="grid gap-5 md:grid-cols-2">
      <div className="min-w-0 space-y-2">
        <Label htmlFor={`${id}-visibility`}>Who can see it</Label>
        <Select value={visibility} onValueChange={value => onChange({ visibility: value as SpaceVisibility, joining: value === 'hidden' ? 'invite' : joining })}>
          <SelectTrigger id={`${id}-visibility`} aria-describedby={`${id}-visibility-hint`}><SelectValue /></SelectTrigger>
          <SelectContent>{(Object.keys(VISIBILITIES) as SpaceVisibility[]).filter(key => canHide || key !== 'hidden').map(key => <SelectItem key={key} value={key}>{VISIBILITIES[key].label}</SelectItem>)}</SelectContent>
        </Select>
        <p id={`${id}-visibility-hint`} className="text-xs text-muted-foreground">{whoSees(visibility, above)}</p>
      </div>
      <div className="min-w-0 space-y-2">
        <Label htmlFor={`${id}-joining`}>How people join</Label>
        <Select value={joining} onValueChange={value => onChange({ visibility, joining: value as SpaceJoining })} disabled={hidden}>
          <SelectTrigger id={`${id}-joining`} aria-describedby={`${id}-joining-hint`}><SelectValue /></SelectTrigger>
          <SelectContent>{(Object.keys(JOINING) as SpaceJoining[]).map(key => <SelectItem key={key} value={key}>{JOINING[key].label}</SelectItem>)}</SelectContent>
        </Select>
        <p id={`${id}-joining-hint`} className="text-xs text-muted-foreground">{JOINING[joining].hint}</p>
      </div>
    </div>
  );
}
