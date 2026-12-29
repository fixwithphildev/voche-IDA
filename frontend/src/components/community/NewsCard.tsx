import { useNavigate } from 'react-router-dom';
import type { BackTo } from '../../hooks/useBackTo';
import type { NewsItem } from '../../services/communityService';
import { Card } from '../ui/card';
import { CardLink } from '../ui/CardLink';
import { SpaceLogo } from './SpaceLogo';

/** What a community announces to everyone. back: the page it is on. */
export function NewsCard({ news, back, heading: Heading = 'h3' }: { news: NewsItem; back: BackTo; heading?: 'h2' | 'h3' }) {
  const navigate = useNavigate();
  const address = `/community/${news.community_id}/posts/${news.post_id}`;
  return (
    <Card className="group flex cursor-pointer flex-col gap-3 p-5 transition-shadow hover:shadow-md" onClick={() => navigate(address, { state: { back } })}>
      <div className="flex items-center gap-3">
        <SpaceLogo
          className="h-10 w-10 text-[10px]"
          space={{ name: news.community_name, short_name: news.community_short_name, colour: news.community_colour, logo: news.community_logo }}
        />
        <p className="min-w-0 text-xs text-muted-foreground">
          <span className="block break-words font-medium text-foreground">{news.community_name}</span>
          {new Date(news.published_at).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })}
        </p>
      </div>
      <Heading className="break-words font-semibold leading-snug group-hover:text-primary-color"><CardLink to={address} back={back}>{news.title}</CardLink></Heading>
      {news.text && <p className="line-clamp-3 break-words text-sm text-muted-foreground">{news.text}</p>}
    </Card>
  );
}
