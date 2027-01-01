import { Link, useParams } from 'react-router-dom';
import {
  BookOpen, Calendar, CheckCircle2, FileText, FlaskConical, Handshake, Loader2, MessageSquareQuote, Plus, Shapes,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { AdminNote } from '../../components/blocks/AdminNote';
import { BlockCard } from '../../components/blocks/BlockCard';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { PageHeader } from '../../components/ui/PageHeader';
import { Skeleton } from '../../components/ui/skeleton';
import { useAuthContext } from '../../contexts/AuthContext';
import { useFollowTopic, useTopicHub } from '../../hooks/useTopics';
import type { BlockHit, BlockKind, BlockSection, TopicDetail } from '../../types/blocks';
import type { RequestType } from '../../types/requests';
import { usePageTitle } from '../../utils/pageTitle';
import { formatDay } from '../../utils/date';
import { REQUEST_TYPES, placesLabel } from '../../utils/requests';

interface SectionConfig {
  key: string;
  kind: BlockKind;
  title: string;
  icon: LucideIcon;
  empty: string;
  next?: { label: string; to: string };
  seeAll?: (topic: TopicDetail) => string;
}

/** The sections, in the order they are shown. One the API doesn't send is skipped. */
const SECTIONS: SectionConfig[] = [
  {
    key: 'trials', kind: 'trial', title: 'Trials', icon: FlaskConical,
    empty: 'No trials are linked to this topic yet.',
    next: { label: 'Browse all trials', to: '/trials' },
    seeAll: topic => `/trials?topic=${topic.slug}`,
  },
  {
    key: 'guides', kind: 'guide', title: 'Guides', icon: BookOpen,
    empty: 'No guides for this topic yet. Your health worker can answer questions in the meantime.',
    next: { label: 'Browse all guides', to: '/guides' },
    seeAll: topic => `/guides?topic=${topic.slug}`,
  },
  {
    key: 'reviews', kind: 'review', title: 'Experience reviews', icon: MessageSquareQuote,
    empty: 'No experience reviews yet. People who joined a trial can share one from its page.',
    next: { label: 'Browse all trials', to: '/trials' },
  },
  {
    key: 'requests', kind: 'request', title: 'Open requests', icon: Handshake,
    empty: 'No open requests for this topic yet.',
    next: { label: 'Go to Requests', to: '/requests' },
    seeAll: topic => `/requests?topic_id=${topic.id}`,
  },
  {
    key: 'events', kind: 'event', title: 'Events', icon: Calendar,
    empty: 'No upcoming events for this topic yet.',
    next: { label: 'Browse all events', to: '/events' },
    seeAll: () => '/events',
  },
  {
    key: 'resources', kind: 'resource', title: 'Resources', icon: FileText,
    empty: 'No resources for this topic yet.',
    next: { label: 'Browse all resources', to: '/resources' },
    seeAll: () => '/resources',
  },
];

/** The two things worth knowing about a block before opening it. */
function tagsFor({ meta, place_codes, block_type }: BlockHit): string[] {
  const text = (value: unknown) => (typeof value === 'string' ? value : '');
  const date = text(meta.date);
  const first =
    text(meta.status) ||
    REQUEST_TYPES[meta.request_type as RequestType]?.label ||
    (date && formatDay(date)) ||
    text(meta.type);
  // Only a Request says that it is for people anywhere. Elsewhere no place means that nobody told us
  const more = place_codes.length - 2;
  const places = block_type === 'request' || place_codes.length
    ? placesLabel(place_codes.slice(0, 2)) + (more > 0 ? ` and ${more} more` : '') : '';
  return [first, places].filter(Boolean);
}

function HubSection({ config, section, topic }: { config: SectionConfig; section: BlockSection; topic: TopicDetail }) {
  const { key, kind, title, icon: Icon, empty, next, seeAll } = config;
  return (
    <section className="space-y-4" aria-labelledby={`topic-${key}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={`topic-${key}`} className="text-xl font-bold flex items-center gap-2">
          <Icon className="text-primary-color" aria-hidden="true" /> {title}
        </h2>
        {seeAll && section.total > section.items.length && (
          <Link to={seeAll(topic)} className="text-sm font-semibold text-primary-color hover:underline">
            See all<span className="sr-only"> {title.toLowerCase()}</span> ({section.total})
          </Link>
        )}
      </div>
      {section.items.length === 0 ? (
        <Card className="p-6 border border-dashed border-[hsl(var(--border))] text-sm">
          <p className="text-muted-foreground">{empty}</p>
          {next && (
            <Link to={next.to} className="mt-2 inline-block font-semibold text-primary-color hover:underline">
              {next.label}
            </Link>
          )}
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {section.items.map(item => (
            <BlockCard
              key={item.id}
              kind={kind}
              title={item.title}
              summary={item.summary}
              href={item.url}
              trustLabel={item.trust_label}
              tags={tagsFor(item)}
            />
          ))}
        </div>
      )}
    </section>
  );
}

export default function TopicPage() {
  const { slug } = useParams();
  const { isAuthenticated, openAuthModal } = useAuthContext();
  const { data: hub, isLoading, error, refetch } = useTopicHub(slug);
  const follow = useFollowTopic(hub?.topic.id);
  usePageTitle(hub?.topic.name);

  if (isLoading) {
    return (
      <div className="space-y-8">
        <Skeleton className="h-48 w-full rounded-3xl" />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[...Array(3)].map((_, i) => <Skeleton key={i} className="h-52 w-full" />)}
        </div>
      </div>
    );
  }

  if (!hub) {
    const missing = (error as { status?: number } | null)?.status === 404;
    return (
      <div className="min-h-[60vh] flex items-center justify-center">
        <Card className="p-12 text-center max-w-md space-y-3 border border-[hsl(var(--border))] bg-[hsl(var(--card))]">
          <Shapes className="mx-auto text-muted-foreground" size={48} aria-hidden="true" />
          <h1 className="text-xl font-bold">{missing ? 'Topic not found' : 'Failed to load this topic'}</h1>
          {!missing && <Button className="cursor-pointer" onClick={() => refetch()}>Retry</Button>}
          <Link to="/topics" className="block text-sm font-semibold text-primary-color hover:underline">
            See all topics
          </Link>
        </Card>
      </div>
    );
  }

  const { topic, sections } = hub;
  const following = isAuthenticated && topic.following;

  const toggleFollow = () => {
    if (!isAuthenticated) {
      openAuthModal('Sign in to your Voche account to follow topics.');
      return;
    }
    follow.mutate(following);
  };

  return (
    <div className="space-y-8 animate-in fade-in duration-500">
      <AdminNote
        hidden={topic.is_published ? undefined : 'This topic is not public.'}
        label="Change this topic" to={`/admin?tab=topics&topic=${topic.slug}`}
      />
      <PageHeader
        title={topic.name}
        description={topic.plain_summary}
        badgeText={topic.topic_type === 'condition' ? 'Condition' : 'Theme'}
        action={topic.is_published && (
          <Button
            variant="hero"
            className="gap-2 font-semibold cursor-pointer"
            onClick={toggleFollow}
            disabled={follow.isPending}
            aria-pressed={following}
          >
            {follow.isPending ? <Loader2 className="animate-spin" /> : following ? <CheckCircle2 /> : <Plus />}
            {following ? 'Following' : 'Follow'}
          </Button>
        )}
      />

      {topic.key_facts.length > 0 && (
        <Card className="p-6 space-y-3 border border-[hsl(var(--border))] bg-[hsl(var(--card))]">
          <h2 className="text-xl font-bold">Key facts</h2>
          <ul className="list-disc ps-5 space-y-1">
            {topic.key_facts.map(fact => <li key={fact}>{fact}</li>)}
          </ul>
        </Card>
      )}

      {SECTIONS.map(config => {
        const section = sections[config.key];
        return section && <HubSection key={config.key} config={config} section={section} topic={topic} />;
      })}
    </div>
  );
}
