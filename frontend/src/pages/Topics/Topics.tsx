import { Shapes } from 'lucide-react';
import { Link } from 'react-router-dom';
import { BlockCard } from '../../components/blocks/BlockCard';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { PageHeader } from '../../components/ui/PageHeader';
import { Skeleton } from '../../components/ui/skeleton';
import { useTopics } from '../../hooks/useTopics';

export default function Topics() {
  const { data, isLoading, isError, refetch } = useTopics();
  const topics = data ?? [];
  // A failed refresh must not hide a list that already loaded
  const failed = isError && !data;

  return (
    <div className="container mx-auto p-4 md:p-8 space-y-8 animate-in fade-in duration-500">
      <PageHeader
        title="Topics"
        description="Start with a condition or theme to find its trials, open requests, events and resources in one place."
        badgeText={topics.length ? `${topics.length} ${topics.length === 1 ? 'Topic' : 'Topics'}` : undefined}
      />

      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[...Array(3)].map((_, i) => <Skeleton key={i} className="h-52 w-full" />)}
        </div>
      ) : failed || topics.length === 0 ? (
        <Card className="p-12 text-center space-y-3 border border-[hsl(var(--border))] bg-[hsl(var(--card))]">
          <Shapes className="mx-auto text-muted-foreground" size={48} aria-hidden="true" />
          <h2 className="text-xl font-bold">{failed ? 'Failed to load topics' : 'No topics yet'}</h2>
          {failed ? (
            <Button className="cursor-pointer" onClick={() => refetch()}>Retry</Button>
          ) : (
            <>
              <p className="text-sm text-muted-foreground">
                No topics are published yet. You can still browse every trial and open request.
              </p>
              <div className="flex flex-wrap justify-center gap-4">
                <Link to="/trials" className="text-sm font-semibold text-primary-color hover:underline">
                  Browse all trials
                </Link>
                <Link to="/requests" className="text-sm font-semibold text-primary-color hover:underline">
                  See open requests
                </Link>
              </div>
            </>
          )}
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {topics.map(topic => (
            <BlockCard
              key={topic.id}
              kind="topic"
              title={topic.name}
              summary={topic.plain_summary}
              href={`/topics/${topic.slug}`}
              tags={[topic.topic_type === 'condition' ? 'Condition' : 'Theme', ...(topic.is_featured ? ['Featured'] : [])]}
            />
          ))}
        </div>
      )}
    </div>
  );
}
