import type { Space } from '../../services/communitySpaceService';
import { cn } from '../../lib/utils';
import { pictureUrl } from '../../utils/pictureUrl';
import { COLOURS } from './spaceInfo';

/** The wide picture at the top of a community's page, or a line in its colour. It says nothing that isn't written below it. */
export function SpaceBanner({ space, className }: { space: Space; className?: string }) {
  const { background } = COLOURS[space.colour];
  if (!space.banner) return <div aria-hidden="true" className={cn('h-3', background, className)} />;
  return <img src={pictureUrl(space.banner)} alt="" width={1280} height={320} className={cn('aspect-[4/1] h-auto w-full object-cover', background, className)} />;
}
