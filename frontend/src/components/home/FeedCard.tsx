import { useNavigate } from 'react-router-dom';
import { BookOpen, Calendar, Megaphone, MessagesSquare, type LucideIcon } from 'lucide-react';
import type { FeedItem } from '../../services/homeService';
import { dateOf, shortDay } from '../../utils/days';
import { dayForMe, timeHere } from '../../utils/events';
import { SpaceLogo } from '../community/SpaceLogo';
import { Card } from '../ui/card';
import { CardLink } from '../ui/CardLink';
import { DayLeaf } from './DayLeaf';

const HOME = { path: '/', name: 'Home' };
const KINDS: Record<FeedItem['kind'] | 'announcement', { label: string; icon: LucideIcon; tone: string }> = {
  announcement: { label: 'Announcement', icon: Megaphone, tone: 'trust-blue' },
  post: { label: 'Discussion', icon: MessagesSquare, tone: 'trust-coral' },
  event: { label: 'Event', icon: Calendar, tone: 'trust-teal' },
  resource: { label: 'Resource', icon: BookOpen, tone: 'trust-purple' },
};
const addressOf = (item: FeedItem) => item.kind === 'post'
  ? `/community/${item.community_id}/posts/${item.item_id}` : `/${item.kind}s/${item.item_id}`;

/** One new thing on the home page of a member: where it comes from, what it is, and how it starts. */
export function FeedCard({ item }: { item: FeedItem }) {
  const navigate = useNavigate();
  const { label, icon: Icon, tone } = KINDS[item.type === 'announcement' ? 'announcement' : item.kind];
  const address = addressOf(item);
  const { event_date, event_time, timezone, starts_at } = item;
  const event = event_date && event_time ? { event_date, event_time, timezone: timezone ?? '', starts_at } : null;
  const day = new Date(item.published_at).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' });
  return (
    <Card className="group cursor-pointer space-y-3 rounded-2xl p-5 transition-shadow hover:shadow-md md:p-6" onClick={() => navigate(address, { state: { back: HOME } })}>
      <div className="flex flex-wrap items-start gap-3">
        <SpaceLogo
          className="h-10 w-10 text-[10px]"
          space={{ name: item.community_name ?? 'VOCHE', short_name: item.community_name ? item.community_short_name : 'VOCHE', colour: item.community_colour ?? 'ink', logo: item.community_logo }}
        />
        <p className="min-w-[140px] flex-1 text-xs text-muted-foreground">
          <span className="block break-words font-medium text-foreground">{item.community_name ?? 'All of VOCHE'}</span>
          {item.is_shared ? 'Shared on ' : ''}{day}
        </p>
        <span className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}><Icon size={13} aria-hidden="true" />{label}</span>
      </div>
      <div className="flex items-start gap-4">
        {event && <DayLeaf day={dateOf(dayForMe(event))} small />}
        <div className="min-w-0 space-y-1.5">
          <h3 className="break-words text-lg font-semibold leading-snug group-hover:text-primary-color"><CardLink to={address} back={HOME}>{item.title}</CardLink></h3>
          {event && <p className="text-sm font-medium">{shortDay(dayForMe(event))} · {timeHere(event)}</p>}
          {item.text && <p className="line-clamp-2 break-words text-sm text-muted-foreground">{item.text}</p>}
        </div>
      </div>
      {item.author_name && <p className="break-words text-xs text-muted-foreground">By {item.author_name}</p>}
    </Card>
  );
}
