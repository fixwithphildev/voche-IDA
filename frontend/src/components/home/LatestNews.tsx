import { useNews } from '../../hooks/useCommunity';
import { NewsCard } from '../community/NewsCard';
import { Section } from './Section';

/** The latest news of the communities. Nothing at all while there is none. */
export function LatestNews() {
  const { data } = useNews({ page: 1, limit: 3 });
  if (!data?.data.length) return null;
  return (
    <Section title="News" text="What the communities announce to everyone." all={{ to: '/news', label: 'All news' }}>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {data.data.map(news => <NewsCard key={news.post_id} news={news} back={{ path: '/', name: 'Home' }} />)}
      </div>
    </Section>
  );
}
