import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { BookOpen, Search, X } from 'lucide-react';
import { BlockCard } from '../../components/blocks/BlockCard';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { PageHeader } from '../../components/ui/PageHeader';
import { Skeleton } from '../../components/ui/skeleton';
import { useGuides } from '../../hooks/useGuides';
import { guideTags } from '../../utils/guides';

export default function Guides() {
  const [params, setParams] = useSearchParams();
  const slug = params.get('topic');
  const [typed, setTyped] = useState('');
  const [search, setSearch] = useState('');

  useEffect(() => {
    const timer = setTimeout(() => setSearch(typed.trim()), 400);
    return () => clearTimeout(timer);
  }, [typed]);

  const { guides, topic, isLoading } = useGuides(search, slug);
  const list = guides.data ?? [];

  const clear = () => {
    setTyped('');
    setSearch('');
    setParams({}, { replace: true });
  };

  return (
    <div className="container mx-auto p-4 md:p-8 space-y-8 animate-in fade-in duration-500">
      <PageHeader
        title="Guides"
        description="Plain-language reading to help you decide, and questions to take to your health worker."
        variant="green"
      />

      <div className="space-y-3">
        <div className="relative">
          <Search className="absolute start-4 top-3.5 h-4 w-4 text-muted-foreground" aria-hidden="true" />
          <Input
            type="search"
            aria-label="Search guides"
            placeholder="Search guides..."
            value={typed}
            maxLength={200}
            onChange={e => setTyped(e.target.value)}
            className="ps-10 h-12 border border-[hsl(var(--border))] bg-[hsl(var(--card))]"
          />
        </div>
        {slug && (
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span>
              {topic.data ? <>Showing guides for the topic <strong>{topic.data.name}</strong></>
                : topic.isError ? 'We could not find that topic, so every guide is shown.' : 'Loading topic...'}
            </span>
            <Button variant="outline" size="sm" className="border-[hsl(var(--border))]" onClick={clear}>
              <X aria-hidden="true" /> Show all guides
            </Button>
          </div>
        )}
      </div>

      {isLoading ? (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[...Array(3)].map((_, i) => <Skeleton key={i} className="h-44 w-full" />)}
        </div>
      ) : list.length === 0 ? (
        <Card className="p-12 text-center space-y-3 border border-[hsl(var(--border))] bg-[hsl(var(--card))]">
          <BookOpen className="mx-auto text-muted-foreground" size={48} aria-hidden="true" />
          <h2 className="text-xl font-bold">
            {!guides.data ? 'Failed to load guides' : search ? 'No guides match'
              : topic.data ? 'No guides for this topic yet' : 'No guides yet'}
          </h2>
          {!guides.data ? (
            <Button onClick={() => guides.refetch()}>Retry</Button>
          ) : search || slug ? (
            <Button variant="outline" className="border-[hsl(var(--border))]" onClick={clear}>Show all guides</Button>
          ) : (
            <Link to="/topics" className="inline-block text-sm font-semibold text-primary-color hover:underline">
              Browse topics
            </Link>
          )}
        </Card>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          {list.map(guide => (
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
    </div>
  );
}
