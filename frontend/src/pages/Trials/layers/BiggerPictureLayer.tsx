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
  const sections = data ? [
    { kind: 'event' as const, title: 'Events', to: '/events', hits: data.events, total: data.events_total },
    { kind: 'resource' as const, title: 'Resources', to: '/resources', hits: data.resources, total: data.resources_total },
  ].filter(section => section.hits.length > 0) : [];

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
      ) : sections.length === 0 ? (
        <EmptyPanel>
          <p className="text-muted-foreground">No related events or resources yet.</p>
          <div className="mt-2 flex flex-wrap gap-4 font-semibold text-primary-color">
            <Link to="/events" className="hover:underline">Browse all events</Link>
            <Link to="/resources" className="hover:underline">Browse all resources</Link>
          </div>
        </EmptyPanel>
      ) : (
        sections.map(({ kind, title, to, hits, total }) => (
          <div key={kind} className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-bold text-lg">{title}</h3>
              {total > hits.length && (
                <Link to={to} className="text-sm font-semibold text-primary-color hover:underline">
                  See all<span className="sr-only"> {title.toLowerCase()}</span> ({total})
                </Link>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
              {hits.slice(0, 3).map(hit => (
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
          </div>
        ))
      )}
    </Layer>
  );
}
