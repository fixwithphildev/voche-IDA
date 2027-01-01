import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, BookOpen, Stethoscope } from 'lucide-react';
import { AdminNote } from '../../components/blocks/AdminNote';
import { GuideText } from '../../components/blocks/GuideText';
import { ReportButton } from '../../components/blocks/ReportButton';
import { TrustBadge } from '../../components/blocks/TrustBadge';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { PageHeader } from '../../components/ui/PageHeader';
import { Skeleton } from '../../components/ui/skeleton';
import { useGuide } from '../../hooks/useGuides';
import { guideTags } from '../../utils/guides';
import { usePageTitle } from '../../utils/pageTitle';

const PANEL = 'border border-[hsl(var(--border))] bg-[hsl(var(--card))]';

function BackToGuides() {
  const navigate = useNavigate();
  return (
    <Button
      variant="ghost"
      onClick={() => navigate("/guides")}
      className="gap-2 pl-0 hover:bg-transparent hover:text-primary-color transition-colors cursor-pointer"
    >
      <ArrowLeft size={16} />
      Back to Guides
    </Button>
  );
}

export default function GuidePage() {
  const { slug } = useParams();
  const { data: guide, isLoading, error, refetch } = useGuide(slug);
  usePageTitle(guide?.title);

  if (isLoading) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <Skeleton className="h-40 w-full rounded-3xl" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }

  if (!guide) {
    const missing = (error as { status?: number } | null)?.status === 404;
    return (
      <div className="min-h-[60vh] flex items-center justify-center">
        <Card className={`p-12 text-center max-w-md space-y-3 ${PANEL}`}>
          <BookOpen className="mx-auto text-muted-foreground" size={48} aria-hidden="true" />
          <h1 className="text-xl font-bold">{missing ? 'Guide not found' : 'Failed to load this guide'}</h1>
          {!missing && <Button onClick={() => refetch()}>Retry</Button>}
          <div><BackToGuides /></div>
        </Card>
      </div>
    );
  }

  return (
    <article className="mx-auto max-w-3xl space-y-6 animate-in fade-in duration-500">
      <BackToGuides />
      <AdminNote
        hidden={guide.status === 'draft' ? 'This guide is a draft.' : guide.status === 'archived' ? 'This guide is hidden.' : undefined}
        label="Change this guide" to={`/admin?tab=guides&guide=${guide.slug}`}
      />
      <PageHeader title={guide.title} description={guideTags(guide).join(' · ')} badgeText="Guide" />

      <div className="flex flex-wrap items-center gap-2">
        <TrustBadge label={guide.trust_label} />
        <ReportButton type="guide" id={guide.id} />
      </div>

      {(guide.reviewers.length > 0 || guide.patient_coauthored) && (
        <Card className={`p-5 space-y-2 text-sm ${PANEL}`}>
          {guide.reviewers.length > 0 && (
            <>
              <h2 className="font-bold">Reviewed by</h2>
              <ul className="space-y-1">
                {guide.reviewers.map(reviewer => (
                  <li key={reviewer.id} className="flex items-center gap-2">
                    <Stethoscope size={16} className="shrink-0 text-primary-color" aria-hidden="true" />
                    <span><span className="font-medium">{reviewer.name}</span>, {reviewer.role_title}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          {guide.patient_coauthored && <p className="text-muted-foreground">Written with patients.</p>}
        </Card>
      )}

      <Card className={`p-6 md:p-8 space-y-4 leading-relaxed break-words ${PANEL}`}>
        <GuideText>{guide.body_markdown}</GuideText>
      </Card>

      {guide.topics.length > 0 && (
        <p className="text-sm">
          <span className="text-muted-foreground">Topics: </span>
          {guide.topics.map((topic, i) => (
            <span key={topic.id}>
              {i > 0 && ', '}
              <Link to={`/topics/${topic.slug}`} className="font-semibold text-primary-color hover:underline">
                {topic.name}
              </Link>
            </span>
          ))}
        </p>
      )}
    </article>
  );
}
