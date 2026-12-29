import { useState } from 'react';
import { Link } from 'react-router-dom';
import { NewsCard } from '../components/community/NewsCard';
import { Button } from '../components/ui/button';
import { PageHeader } from '../components/ui/PageHeader';
import { Skeleton } from '../components/ui/skeleton';
import { useNews } from '../hooks/useCommunity';

/** The announcements that communities shared with all of VOCHE. Open to everyone. */
export default function News() {
  const [page, setPage] = useState(1);
  const { data, isLoading, error } = useNews({ page, limit: 12 });
  const pages = data?.meta.pages ?? 1;
  const turnTo = (next: number) => { setPage(next); window.scrollTo({ top: 0, behavior: 'smooth' }); };
  return (
    <div className="container mx-auto p-4 md:p-8">
      <PageHeader title="News" description="What the communities on VOCHE announce to everyone." />
      {isLoading ? <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">{[0, 1, 2].map(n => <Skeleton key={n} className="h-48" />)}</div>
        : error || !data ? <p role="alert">The news could not be loaded. Please try again later.</p>
          : data.data.length === 0 ? (
            <p className="text-muted-foreground">
              There is no news yet. Meanwhile, have a look at the <Link to="/community" className="font-medium text-primary-color underline underline-offset-2">communities</Link>.
            </p>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {data.data.map(news => <NewsCard key={news.post_id} news={news} back={{ path: '/news', name: 'News' }} heading="h2" />)}
            </div>
          )}
      {pages > 1 && (
        <nav aria-label="Pages of the news" className="mt-8 flex flex-wrap items-center justify-center gap-4">
          <Button variant="outline" onClick={() => turnTo(page - 1)} disabled={page === 1}>Newer</Button>
          <span className="text-sm text-muted-foreground">Page {page} of {pages}</span>
          <Button variant="outline" onClick={() => turnTo(page + 1)} disabled={page >= pages}>Older</Button>
        </nav>
      )}
    </div>
  );
}
