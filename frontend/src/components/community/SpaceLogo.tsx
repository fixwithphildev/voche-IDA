import type { SpaceSummary } from '../../services/communitySpaceService';
import { pictureUrl } from '../../utils/pictureUrl';
import { COLOURS } from './spaceInfo';

/** "IDA": its short name when that is short enough, or the first letters of its name. */
export const shortNameOf = (space: Pick<SpaceSummary, 'name' | 'short_name'>) =>
  space.short_name && space.short_name.length <= 5
    ? space.short_name
    : space.name.split(/\s+/).filter(word => /^[A-Z]/.test(word)).map(word => word[0]).join('').slice(0, 3) || space.name.slice(0, 2);

/** The logo of a community, or its short name on its colour. The full name is always written next to it. */
export function SpaceLogo({ space, className = 'h-14 w-14 text-sm' }: { space: Pick<SpaceSummary, 'name' | 'short_name' | 'colour' | 'logo'>; className?: string }) {
  const shape = `flex shrink-0 items-center justify-center overflow-hidden rounded-xl ${className}`;
  if (space.logo) {
    return <span className={`${shape} border border-border bg-white p-1`}><img src={pictureUrl(space.logo)} alt="" className="max-h-full max-w-full object-contain" /></span>;
  }
  return <span aria-hidden="true" className={`${shape} border border-white/20 font-bold tracking-tight text-white ${COLOURS[space.colour].background}`}>{shortNameOf(space)}</span>;
}
