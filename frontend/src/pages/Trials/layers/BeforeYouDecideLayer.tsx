import { Link } from 'react-router-dom';
import { BookOpen } from 'lucide-react';
import { BlockCard } from '../../../components/blocks/BlockCard';
import { Skeleton } from '../../../components/ui/skeleton';
import { useTrialGuides } from '../../../hooks/useGuides';
import { guideTags } from '../../../utils/guides';
import { EmptyPanel, Layer, LoadFailed } from './Layer';

/** Layer 2: the guides pinned to the trial, then the ones every trial has. */
export function BeforeYouDecideLayer({ trialId }: { trialId: string }) {
  const { data: guides, isLoading, refetch } = useTrialGuides(trialId);
  return (
    <Layer id="before" title="Before you decide" icon={BookOpen}>
      {isLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
          {[...Array(2)].map((_, i) => <Skeleton key={i} className="h-44 w-full" />)}
        </div>
      ) : !guides ? (
        <LoadFailed what="the guides" onRetry={() => refetch()} />
      ) : guides.length === 0 ? (
        <EmptyPanel>
          <p className="text-muted-foreground">
            No guides are linked to this trial yet. Your health worker can answer questions in the meantime.
          </p>
          <Link to="/guides" className="mt-2 inline-block font-semibold text-primary-color hover:underline">
            Browse all guides
          </Link>
        </EmptyPanel>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
          {guides.map(guide => (
            <BlockCard
              key={guide.id}
              kind="guide"
              title={guide.title}
              href={`/guides/${guide.slug}`}
              trustLabel={guide.trust_label}
              tags={guideTags(guide)}
            />
          ))}
        </div>
      )}
    </Layer>
  );
}
