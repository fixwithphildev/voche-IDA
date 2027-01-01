import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Plus } from 'lucide-react';
import { useSpaces } from '../../hooks/useCommunitySpaces';
import type { SpaceSummary } from '../../services/communitySpaceService';
import { pictureUrl } from '../../utils/pictureUrl';
import { COLOURS } from '../community/spaceInfo';
import { shortNameOf } from '../community/SpaceLogo';
import { Skeleton } from '../ui/skeleton';

const DOORS = 4;

/** The communities someone is in, those that are in no other one first. rest: for which there is no door. */
export function useMyCommunities() {
  const { data = [], isLoading, error } = useSpaces();
  const mine = data.filter(space => space.my_status === 'active').sort((one, other) => Number(!!one.parent_slug) - Number(!!other.parent_slug));
  const others = data.filter(space => !space.my_status && !space.parent_slug && !space.is_joint);
  return { mine, rest: mine.slice(DOORS), others, isLoading, error };
}

/** A door for each community of a member, on the dark opening. Without one: the doors of some they could go to. */
export function MyDoors() {
  const { mine, others, isLoading, error } = useMyCommunities();
  const doors = mine.length > 0 ? mine.slice(0, DOORS) : others.slice(0, DOORS - 1);
  return (
    <section aria-labelledby="my-doors" className="space-y-5">
      <h2 id="my-doors" className="text-lg font-semibold">{isLoading || error || mine.length > 0 ? 'Your communities' : 'Find your community'}</h2>
      {isLoading ? <Skeleton className="h-44 bg-white/10" />
        : error ? <p role="alert">Your communities could not be loaded. Please try again later.</p>
          : (
            <ul className="flex">
              {doors.map(space => <li key={space.slug} className="min-w-0 flex-1"><Door to={`/community/${space.slug}`} name={space.name} colour={COLOURS[space.colour].background}><Sign space={space} /></Door></li>)}
              {doors.length < DOORS && (
                <li className="min-w-0 flex-1"><Door to="/community" name={mine.length > 0 ? 'Find another one' : 'All communities'} colour="bg-[#3a4062]"><Plus size={26} aria-hidden="true" /></Door></li>
              )}
            </ul>
          )}
    </section>
  );
}

const Sign = ({ space }: { space: SpaceSummary }) => space.logo
  ? <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-white p-1 sm:h-12 sm:w-12"><img src={pictureUrl(space.logo)} alt="" className="max-h-full max-w-full object-contain" /></span>
  : <>{shortNameOf(space)}</>;

/** It opens a little when someone points at it. */
function Door({ to, name, colour, children }: { to: string; name: string; colour: string; children: ReactNode }) {
  return (
    <Link to={to} className="group block h-full rounded-lg pb-1 text-center outline-offset-4">
      <span aria-hidden="true" className="flex justify-center border-b-4 border-white/60 px-2 sm:px-3">
        <span className="block aspect-[3/5] w-full max-w-[6.5rem] rounded-t-lg border-4 border-b-0 border-white bg-[#fef3c7] [perspective:420px] sm:border-[6px] sm:border-b-0">
          <span className={`relative flex h-full origin-left items-start justify-center pt-[28%] text-sm font-bold tracking-tight text-white transition-transform group-hover:[transform:rotateY(-32deg)] group-focus-visible:[transform:rotateY(-32deg)] sm:text-lg ${colour}`}>
            {children}
            <span className="absolute right-1.5 top-[56%] h-2 w-2 rounded-full bg-white" />
          </span>
        </span>
      </span>
      <span className="mt-2.5 block break-words px-1 text-xs font-medium leading-snug group-hover:underline group-hover:underline-offset-4 sm:text-sm">{name}</span>
    </Link>
  );
}
