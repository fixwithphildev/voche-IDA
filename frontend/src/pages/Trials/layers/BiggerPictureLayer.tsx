import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Shapes } from 'lucide-react';
import { BlockCard } from '../../../components/blocks/BlockCard';
import { Skeleton } from '../../../components/ui/skeleton';
import { useAuthContext } from '../../../contexts/AuthContext';
import { trialService } from '../../../services/trialService';
import type { BlockHit, TopicCard } from '../../../types/blocks';
import { formatDay } from '../../../utils/date';
import { EmptyPanel, Layer, LoadFailed } from './Layer';

function tagsFor({ meta }: BlockHit): string[] {
  if (typeof meta.date === 'string') return [formatDay(meta.date)];
  return typeof meta.type === 'string' ? [meta.type] : [];
}

/** Layer 5: events and resources that share a topic with the trial. */
export function BiggerPictureLayer({ trialId, topics }: { trialId: string; topics: TopicCard[] }) {
  const { user } = useAuthContext();
  const { data, isLoading, refetch } = useQuery({
    queryKey: ['trial', trialId, 'related', user?.id ?? 'visitor'],
    queryFn: () => trialService.getRelated(trialId),
  });
  const items = data ? [
    ...data.events.map(hit => ({ kind: 'event' as const, hit })),
    ...data.resources.map(hit => ({ kind: 'resource' as const, hit })),
  ] : [];

  return (
    <Layer id="bigger-picture" title="Bigger picture" icon={Shapes}>
      {topics.length > 0 && (
        <p className="text-sm">
          <span className="text-muted-foreground">Read more about </span>
          {topics.map((topic, i) => (
            <span key={topic.id}>
              {i > 0 && ', '}
              <Link to={`/topics/${topic.slug}`} className="font-semibold text-primary-color hover:underline">
                {topic.name}
              </Link>
            </span>
          ))}
        </p>
      )}
      {isLoading ? (
        <Skeleton className="h-44 w-full" />
      ) : !data ? (
        <LoadFailed what="related events and resources" onRetry={() => refetch()} />
      ) : items.length === 0 ? (
        <EmptyPanel>
          <p className="text-muted-foreground">No related events or resources yet.</p>
          <div className="mt-2 flex flex-wrap gap-4 font-semibold text-primary-color">
            <Link to="/events" className="hover:underline">Browse all events</Link>
            <Link to="/resources" className="hover:underline">Browse all resources</Link>
          </div>
        </EmptyPanel>
      ) : (
        <div className="grid sm:grid-cols-2 gap-4">
          {items.map(({ kind, hit }) => (
            <BlockCard
              key={hit.id}
              kind={kind}
              title={hit.title}
              summary={hit.summary}
              href={hit.url}
              trustLabel={hit.trust_label}
              tags={tagsFor(hit)}
            />
          ))}
        </div>
      )}
    </Layer>
  );
}
