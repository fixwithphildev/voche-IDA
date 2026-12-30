import { useState } from 'react';
import { Loader2, MessageSquareQuote, Star } from 'lucide-react';
import { ReportButton } from '../../../components/blocks/ReportButton';
import { TrustBadge } from '../../../components/blocks/TrustBadge';
import { ReviewFormModal } from '../../../components/trials/ReviewFormModal';
import { Button } from '../../../components/ui/button';
import { Card } from '../../../components/ui/card';
import { Skeleton } from '../../../components/ui/skeleton';
import { useAuthContext } from '../../../contexts/AuthContext';
import { useReviews } from '../../../hooks/useReviews';
import { RATING_LABELS, type ExperienceReview, type RatingKey } from '../../../types/blocks';
import { formatDay } from '../../../utils/date';
import { EmptyPanel, Layer, LoadFailed, PANEL } from './Layer';

const KEYS = Object.keys(RATING_LABELS) as RatingKey[];

function Stars({ value }: { value: number }) {
  return (
    <span className="inline-flex" role="img" aria-label={`${value} out of 5`}>
      {[1, 2, 3, 4, 5].map(star => (
        <Star
          key={star}
          size={16}
          aria-hidden="true"
          className={star <= Math.round(value) ? 'fill-amber-400 text-amber-500' : 'text-muted-foreground'}
        />
      ))}
    </span>
  );
}

function ReviewCard({ review }: { review: ExperienceReview }) {
  const rated = KEYS.filter(key => key !== 'overall' && review[`${key}_rating`] != null);
  return (
    <li>
      <Card className={`p-5 space-y-3 ${PANEL}`}>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="font-bold">{review.author_name}{review.is_mine && ' (you)'}</h3>
            <p className="text-xs text-muted-foreground">
              {review.participation_date ? `Took part ${formatDay(review.participation_date)}` : 'Took part'}
              {review.enrolled_via_voche && ', joined through VOCHE'}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <TrustBadge label={review.trust_label} />
            {!review.is_mine && <ReportButton type="experience_review" id={review.id} iconOnly />}
          </div>
        </div>
        <Stars value={review.overall_rating} />
        {review.review_text && <p className="leading-relaxed whitespace-pre-line break-words">{review.review_text}</p>}
        {rated.length > 0 && (
          <ul className="flex flex-wrap gap-2 text-xs font-medium text-muted-foreground">
            {rated.map(key => (
              <li key={key} className="rounded bg-[hsl(var(--muted))] px-2 py-1">
                {RATING_LABELS[key]} {review[`${key}_rating`]}/5
              </li>
            ))}
          </ul>
        )}
      </Card>
    </li>
  );
}

/** Layer 3: how the trial was run, from people who took part. */
export function PeopleLikeYouLayer({ trialId }: { trialId: string }) {
  const { isAuthenticated, openAuthModal } = useAuthContext();
  const { data, isLoading, refetch, hasNextPage, fetchNextPage, isFetchingNextPage } = useReviews(trialId);
  const [writing, setWriting] = useState(false);

  const summary = data?.pages[0];
  const reviews = data?.pages.flatMap(page => page.reviews) ?? [];

  const share = () => {
    if (!isAuthenticated) {
      openAuthModal('Sign in to your Voche account to share your experience.');
      return;
    }
    setWriting(true);
  };

  return (
    <Layer id="reviews" title="People like you" icon={MessageSquareQuote}>
      {isLoading ? (
        <Skeleton className="h-48 w-full" />
      ) : !summary ? (
        <LoadFailed what="the reviews" onRetry={() => refetch()} />
      ) : summary.count === 0 ? (
        <EmptyPanel>
          <p className="text-muted-foreground">
            No experience reviews yet. If you joined this trial, you can be the first to say how it was run.
          </p>
        </EmptyPanel>
      ) : (
        <>
          <Card className={`p-5 ${PANEL}`}>
            <p className="text-sm text-muted-foreground mb-3">
              Average of {summary.count} {summary.count === 1 ? 'review' : 'reviews'}, out of 5
            </p>
            <dl className="grid grid-cols-2 sm:grid-cols-5 gap-4">
              {KEYS.map(key => (
                <div key={key} className="flex flex-col-reverse">
                  <dt className="text-xs text-muted-foreground">{RATING_LABELS[key]}</dt>
                  <dd className="text-2xl font-bold">{summary.averages[key]?.toFixed(1) ?? 'n/a'}</dd>
                </div>
              ))}
            </dl>
          </Card>
          <ul className="space-y-4">
            {reviews.map(review => <ReviewCard key={review.id} review={review} />)}
          </ul>
        </>
      )}

      <div className="flex flex-wrap gap-3">
        {hasNextPage && (
          <Button
            variant="outline"
            className="border-[hsl(var(--border))]"
            onClick={() => fetchNextPage()}
            disabled={isFetchingNextPage}
          >
            {isFetchingNextPage && <Loader2 className="animate-spin" />}
            {data && data.pages.length > 1 ? 'Show more reviews' : `See all ${summary?.count} reviews`}
          </Button>
        )}
        <Button variant="outline" className="border-[hsl(var(--border))]" onClick={share}>
          Share your experience
        </Button>
      </div>

      <ReviewFormModal trialId={trialId} open={writing && isAuthenticated} onOpenChange={setWriting} />
    </Layer>
  );
}
