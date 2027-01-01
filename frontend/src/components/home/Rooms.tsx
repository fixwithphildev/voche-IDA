import { Link } from 'react-router-dom';
import { ArrowRight, UserPlus, Users } from 'lucide-react';
import { useSpaces } from '../../hooks/useCommunitySpaces';
import type { SpaceSummary } from '../../services/communitySpaceService';
import { count } from '../../utils/count';
import { COLOURS, JOINING, VISIBILITIES } from '../community/spaceInfo';
import { shortNameOf, SpaceLogo } from '../community/SpaceLogo';
import { Skeleton } from '../ui/skeleton';
import { Band } from './Band';

/** The communities as the rooms of the house, each in its own colour. */
export function Rooms() {
  const { data = [], isLoading, error } = useSpaces();
  const spaces = data.filter(space => !space.parent_slug && !space.is_joint); // the others are on the page of their community
  return (
    <Band
      title="One door, many rooms" all={{ to: '/community', label: 'All communities' }}
      text="Everyone comes in through the same door. Behind it, each health community has its own room, with its own members, rules and moderators."
    >
      {error ? <p role="alert">The communities could not be loaded. Please try again later.</p>
        : !isLoading && spaces.length === 0 ? <p className="text-muted-foreground">There are no communities yet.</p>
          : (
            <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {isLoading ? [0, 1, 2].map(n => <li key={n}><Skeleton className="h-56 rounded-2xl" /></li>)
                : spaces.slice(0, 6).map(space => <li key={space.slug}><Room space={space} /></li>)}
            </ul>
          )}
    </Band>
  );
}

function Room({ space }: { space: SpaceSummary }) {
  const { label, icon: Icon } = VISIBILITIES[space.visibility];
  return (
    <Link
      to={`/community/${space.slug}`}
      className={`group relative flex h-full min-h-56 flex-col overflow-hidden rounded-2xl border border-white/10 p-6 text-white shadow-sm transition-shadow hover:shadow-lg ${COLOURS[space.colour].background}`}
    >
      <span aria-hidden="true" className="absolute -right-14 -top-14 h-44 w-44 rounded-full border-[26px] border-white/10" />
      {space.logo ? <SpaceLogo space={space} className="h-12 w-12" />
        : <span aria-hidden="true" className="text-3xl font-bold tracking-tight">{shortNameOf(space)}</span>}
      <h3 className="mt-5 break-words text-xl font-semibold leading-snug group-hover:underline group-hover:underline-offset-4">{space.name}</h3>
      {space.description && <p className="mt-1.5 line-clamp-3">{space.description}</p>}
      <div className="mt-auto flex items-end justify-between gap-4 pt-5 text-sm">
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          <span className="flex items-center gap-1.5"><Icon size={15} aria-hidden="true" />{label}</span>
          <span className="flex items-center gap-1.5"><UserPlus size={15} aria-hidden="true" />{JOINING[space.joining].card}</span>
          {space.member_count > 0 && <span className="flex items-center gap-1.5"><Users size={15} aria-hidden="true" />{count(space.member_count, 'member')}</span>}
        </div>
        <ArrowRight size={20} className="shrink-0 transition-transform group-hover:translate-x-1" aria-hidden="true" />
      </div>
    </Link>
  );
}
