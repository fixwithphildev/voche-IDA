import { useNavigate } from 'react-router-dom';
import { CalendarClock, CircleCheck, Languages, UserPlus, Users } from 'lucide-react';
import type { SpaceSummary } from '../../services/communitySpaceService';
import { count } from '../../utils/count';
import { languageName } from '../../utils/places';
import { Badge } from '../ui/badge';
import { Card } from '../ui/card';
import { CardLink } from '../ui/CardLink';
import { JOINING, namesAbove, progressOf, ROLES, VISIBILITIES } from './spaceInfo';
import { SpaceLogo } from './SpaceLogo';

/** One community in the list: who it is, who can read it, and whether you are in it or how you can join. */
export function SpaceCard({ space, showParent = false }: { space: SpaceSummary; showParent?: boolean }) {
  const navigate = useNavigate();
  const { label, icon: Icon } = VISIBILITIES[space.visibility];
  const mine = space.my_status === 'active' && space.my_role ? `You are ${space.my_role === 'admin' || space.my_role === 'owner' ? 'an' : 'a'} ${ROLES[space.my_role].label.toLowerCase()}`
    : space.my_status === 'requested' ? 'You asked to join' : null;
  const progress = progressOf(space);
  const ProgressIcon = space.finished_at ? CircleCheck : CalendarClock;
  return (
    <Card className="group flex cursor-pointer flex-col gap-3 p-5 transition-shadow hover:shadow-md" onClick={() => navigate(`/community/${space.slug}`)}>
      <div className="flex items-center gap-3">
        <SpaceLogo space={space} className="h-12 w-12 text-xs" />
        <div className="min-w-0">
          <h3 className="break-words font-semibold leading-snug group-hover:text-primary-color">
            <CardLink to={`/community/${space.slug}`}>{space.name}</CardLink>
          </h3>
          {showParent && space.parent_name && <p className="text-xs text-muted-foreground">{space.parent_name}</p>}
          {space.is_joint && <p className="break-words text-xs text-muted-foreground">Run by {namesAbove(...space.partners.map(partner => partner.short_name || partner.name))}</p>}
        </div>
      </div>
      {space.description && <p className="line-clamp-3 text-sm text-muted-foreground">{space.description}</p>}
      <div className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5"><Icon size={14} aria-hidden="true" />{label}</span>
        {space.member_count > 0 && <span className="flex items-center gap-1.5"><Users size={14} aria-hidden="true" />{count(space.member_count, 'member')}</span>}
        {!mine && !space.finished_at && <span className="flex items-center gap-1.5"><UserPlus size={14} aria-hidden="true" />{JOINING[space.joining].card}</span>}
        {space.language !== 'en' && <span className="flex items-center gap-1.5"><Languages size={14} aria-hidden="true" />{languageName(space.language)}</span>}
        {progress && <span className="flex items-center gap-1.5"><ProgressIcon size={14} aria-hidden="true" />{progress}</span>}
        {mine && <Badge variant="secondary" className="bg-primary-color/10 text-primary-color">{mine}</Badge>}
      </div>
    </Card>
  );
}
