import { useState } from 'react';
import { BookOpen, Plus } from 'lucide-react';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { CardLink } from '../ui/CardLink';
import { Skeleton } from '../ui/skeleton';
import { SubmitResourceModal } from '../resources/SubmitResourceModal';
import { TakenOutResources } from '../resources/TakenOutResources';
import { useSpaceResources } from '../../hooks/useCommunityItems';
import type { Space } from '../../services/communitySpaceService';
import { MyWaitingItems } from './MyWaitingItems';
import { SharedFrom } from './SharedFrom';

/** The files, links and videos of one community. */
export function SpaceResources({ space }: { space: Space }) {
  const [page, setPage] = useState(1);
  const [sharing, setSharing] = useState(false);
  const { data, isLoading, error } = useSpaceResources(space.community_id, page);
  const resources = data?.data ?? [];
  const pages = data?.meta.pages ?? 1;

  return (
    <div className="space-y-6">
      {space.can_write && (
        <div className="flex justify-end">
          <Button className="cursor-pointer gap-2" onClick={() => setSharing(true)}><Plus size={18} />Share a resource</Button>
          <SubmitResourceModal open={sharing} onOpenChange={setSharing} space={space} />
        </div>
      )}
      <MyWaitingItems space={space} kind="resource" />
      <TakenOutResources communityId={space.community_id} canSee={!!space.can_moderate} />
      {isLoading ? <Skeleton className="h-40 w-full rounded-xl" /> : error ? (
        <Card role="alert" className="p-10 text-center text-muted-foreground">The resources could not be loaded. Please try again later.</Card>
      ) : resources.length === 0 ? (
        <Card className="space-y-2 border-dashed p-10 text-center shadow-none">
          <BookOpen size={40} className="mx-auto text-muted-foreground opacity-40" aria-hidden="true" />
          <h2 className="font-medium">No resources yet</h2>
          <p className="text-sm text-muted-foreground">{space.can_write ? 'Share the first document, video or link.' : 'Come back later.'}</p>
        </Card>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2">
          {resources.map(resource => (
            <li key={resource.resource_id} className="min-w-0">
              <Card className="h-full space-y-2 p-5 shadow-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline" className="font-normal capitalize text-muted-foreground">{resource.type}</Badge>
                  <span className="text-xs text-muted-foreground">{[resource.category, resource.disease_area].filter(Boolean).join(' · ')}</span>
                  <SharedFrom item={resource} here={space.slug} />
                </div>
                <h3 className="break-words font-semibold"><CardLink to={`/resources/${resource.resource_id}`} back={{ path: `/community/${space.slug}?tab=resources`, name: space.name }}>{resource.title}</CardLink></h3>
                <p className="line-clamp-3 break-words text-sm text-muted-foreground">{resource.description}</p>
              </Card>
            </li>
          ))}
        </ul>
      )}
      {pages > 1 && (
        <div className="flex items-center justify-center gap-4 py-4">
          <Button variant="outline" className="cursor-pointer" onClick={() => setPage(page - 1)} disabled={page === 1}>Previous</Button>
          <span className="text-sm font-medium">Page {page} of {pages}</span>
          <Button variant="outline" className="cursor-pointer" onClick={() => setPage(page + 1)} disabled={page >= pages}>Next</Button>
        </div>
      )}
    </div>
  );
}
