import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ExternalLink, Pencil, Plus, Shapes } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useAllTopics, useTopicToChange } from '../../hooks/useTopics';
import type { LinkKind, TopicRow } from '../../types/blocks';
import { count } from '../../utils/count';
import { EmptyState, LoadingCards, ToneBadge } from './AdminParts';
import TopicForm from './TopicForm';
import TopicLinks from './TopicLinks';

const KINDS: [LinkKind, string][] = [['trial', 'trial'], ['guide', 'guide'], ['event', 'event'], ['resource', 'resource']];

/** Only for the VOCHE admins: every topic, the form to write or change one, and what belongs to it. */
export default function TopicsPanel() {
  const [params, setParams] = useSearchParams();
  const slug = params.get('topic');
  const open = (which?: Record<string, string>) => {
    setParams({ tab: 'topics', ...which });
    window.scrollTo({ top: 0 });
  };
  const back = () => open();

  if (params.get('write')) return <TopicForm key="new" onDone={back} onMade={topic => open({ topic: topic.slug, view: 'links' })} />;
  if (slug && params.get('view') === 'links') return <Belongs slug={slug} onDone={back} />;
  if (slug) return <ChangeTopic key={slug} slug={slug} onDone={back} />;
  return <TopicList onWrite={() => open({ write: '1' })} onChange={topic => open({ topic: topic.slug })} onLinks={topic => open({ topic: topic.slug, view: 'links' })} />;
}

function NotThere({ missing, onRetry, onDone }: { missing: boolean; onRetry: () => void; onDone: () => void }) {
  return (
    <Card className="space-y-3 p-8 text-center">
      <p className="font-semibold">{missing ? 'This topic was not found. Its address may have changed.' : 'The topic could not be loaded.'}</p>
      <div className="flex flex-wrap justify-center gap-2">
        {!missing && <Button onClick={onRetry}>Try again</Button>}
        <Button variant="outline" onClick={onDone}>Back to the topics</Button>
      </div>
    </Card>
  );
}

function ChangeTopic({ slug, onDone }: { slug: string; onDone: () => void }) {
  const { data, isLoading, error, refetch } = useTopicToChange(slug);
  const [round, setRound] = useState(0);
  if (isLoading) return <LoadingCards />;
  if (!data) return <NotThere missing={(error as { status?: number } | null)?.status === 404} onRetry={() => refetch()} onDone={onDone} />;
  return <TopicForm key={round} topic={data} onDone={onDone} onRestart={() => setRound(r => r + 1)} onNewest={() => refetch()} />;
}

function Belongs({ slug, onDone }: { slug: string; onDone: () => void }) {
  const { data, isFetching, refetch } = useAllTopics();
  const topic = data?.find(t => t.slug === slug);
  // A topic that was just written isn't in the list from before
  if (!topic && isFetching) return <LoadingCards />;
  if (!topic) return <NotThere missing={!!data} onRetry={() => refetch()} onDone={onDone} />;
  return <TopicLinks topic={topic} onDone={onDone} />;
}

function TopicList({ onWrite, onChange, onLinks }: {
  onWrite: () => void; onChange: (topic: TopicRow) => void; onLinks: (topic: TopicRow) => void;
}) {
  const { data, isLoading, refetch } = useAllTopics();
  if (isLoading) return <LoadingCards />;
  if (!data) {
    return (
      <div className="flex flex-wrap items-center gap-3 text-sm" role="alert">
        <p className="text-muted-foreground">The topics could not be loaded.</p>
        <Button size="sm" variant="outline" onClick={() => refetch()}>Try again</Button>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">{count(data.length, 'topic')}</p>
        <Button onClick={onWrite}><Plus /> Write a topic</Button>
      </div>
      {data.length === 0 ? (
        <EmptyState icon={<Shapes size={28} />} title="No topics yet" text="A topic collects the trials, guides, events and resources about one condition or theme." />
      ) : (
        <Card className="p-0">
          <ul className="divide-y divide-border">
            {data.map(topic => (
              <li key={topic.id} className="flex flex-wrap items-center gap-x-6 gap-y-3 p-4">
                <div className="min-w-[min(240px,100%)] flex-1 space-y-1">
                  <h3 className="break-words font-medium">{topic.name}</h3>
                  <p className="text-xs text-muted-foreground">
                    {[
                      topic.topic_type === 'condition' ? 'Condition' : 'Theme',
                      ...KINDS.filter(([kind]) => topic.links[kind]).map(([kind, word]) => count(topic.links[kind]!, word)),
                      count(topic.followers, 'follower'),
                    ].join(' · ')}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {topic.is_featured && <ToneBadge tone="blue">Featured</ToneBadge>}
                  <ToneBadge tone={topic.is_published ? 'green' : 'gray'}>{topic.is_published ? 'Published' : 'Not public'}</ToneBadge>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" aria-label={`Change ${topic.name}`} onClick={() => onChange(topic)}><Pencil /> Change</Button>
                  <Button size="sm" variant="outline" aria-label={`What belongs to ${topic.name}`} onClick={() => onLinks(topic)}>What belongs to it</Button>
                  <Button asChild size="sm" variant="ghost"><Link to={`/topics/${topic.slug}`} aria-label={`Open the page of ${topic.name}`}><ExternalLink /> Open</Link></Button>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
