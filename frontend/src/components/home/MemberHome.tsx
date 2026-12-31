import { useId, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { BookOpen, Check, ChevronRight, FlaskConical, Handshake, MessageSquare, UsersRound, type LucideIcon } from 'lucide-react';
import { useSpaces } from '../../hooks/useCommunitySpaces';
import { useCalendar, useFeed } from '../../hooks/useHome';
import { useNotificationFeed } from '../../hooks/useNotifications';
import { useTrials } from '../../hooks/useTrials';
import { countriesOf } from '../../utils/trials';
import type { CalendarEvent } from '../../services/homeService';
import type { ClinicalTrial, User } from '../../types/db';
import { dashboardPathFor } from '../../utils/dashboard';
import { addDays, dateOf, today } from '../../utils/days';
import { dayForMe, isEventOver, timeHere } from '../../utils/events';
import { SpaceLogo } from '../community/SpaceLogo';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { PageHeader } from '../ui/PageHeader';
import { Skeleton } from '../ui/skeleton';
import { FeedCard } from './FeedCard';
import { Section } from './Section';

const HOME = { path: '/', name: 'Home' };
const LINK = 'font-medium text-primary-color underline underline-offset-2';

const SHORTCUTS: { to: string; title: string; text: string; icon: LucideIcon; colour: string }[] = [
  { to: '/trials', title: 'Clinical trials', text: 'Search for trials and save them.', icon: FlaskConical, colour: 'trust-blue' },
  { to: '/requests', title: 'Requests', text: 'Ask for help, or offer yours.', icon: Handshake, colour: 'trust-coral' },
  { to: '/resources', title: 'Resources', text: 'Guides, toolkits and reports.', icon: BookOpen, colour: 'trust-purple' },
  { to: '/directory', title: 'People directory', text: 'Find other members.', icon: UsersRound, colour: 'trust-teal' },
];

/** The front page of someone who is signed in: what is new for them, and what is coming. */
export function MemberHome({ user }: { user: User }) {
  return (
    <div className="container mx-auto space-y-10 p-4 md:p-8">
      <PageHeader
        title={`Hi, ${user.display_name || 'there'}!`}
        description="This is what is new in your communities and on VOCHE."
        action={
          <div className="flex flex-wrap gap-3">
            <Button asChild variant="hero" size="lg"><Link to="/messages"><MessageSquare /> Messages</Link></Button>
            <Button asChild variant="outline" size="lg" className="border-white/40 bg-transparent text-white hover:bg-white/10 hover:text-white">
              <Link to={dashboardPathFor(user.user_type)}>My profile</Link>
            </Button>
          </div>
        }
      />
      <div className="grid grid-cols-1 items-start gap-10 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Feed />
        <div className="space-y-8">
          <ComingUp />
          <MyCommunities />
          <LatestNotifications />
        </div>
      </div>

      <Section title="Go to">
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {SHORTCUTS.map(({ to, title, text, icon: Icon, colour }) => (
            <li key={to}>
              <Link to={to} className="group block h-full rounded-xl">
                <Card className="flex h-full items-center gap-4 p-4 transition-shadow group-hover:shadow-md">
                  <span className={`${colour} flex h-11 w-11 shrink-0 items-center justify-center rounded-xl`}><Icon size={22} aria-hidden="true" /></span>
                  <span className="min-w-0">
                    <span className="block font-semibold group-hover:text-primary-color">{title}</span>
                    <span className="block text-sm text-muted-foreground">{text}</span>
                  </span>
                </Card>
              </Link>
            </li>
          ))}
        </ul>
      </Section>
      <LatestTrials />
    </div>
  );
}

function Feed() {
  const [onlyMine, setOnlyMine] = useState(false);
  const { data, isLoading, error, hasNextPage, isFetchingNextPage, fetchNextPage } = useFeed(onlyMine);
  // Something new in the meantime moves the others to the next page, so one can come twice
  const items = [...new Map(data?.pages.flatMap(page => page.data).map(item => [item.item_id, item])).values()];
  return (
    <Section title="What is new" all={{ to: '/news', label: 'All news' }}>
      <div className="flex flex-wrap gap-2" role="group" aria-label="What to show">
        {[{ mine: false, label: 'Everything' }, { mine: true, label: 'Only my communities' }].map(({ mine, label }) => (
          <Button key={label} size="sm" variant={onlyMine === mine ? 'default' : 'outline'} aria-pressed={onlyMine === mine} className="min-h-10 cursor-pointer" onClick={() => setOnlyMine(mine)}>
            {label}
          </Button>
        ))}
      </div>
      {isLoading ? <div className="space-y-4">{[0, 1, 2].map(n => <Skeleton key={n} className="h-36" />)}</div>
        : error ? <p role="alert" className="text-sm">What is new could not be loaded. Please try again later.</p>
          : items.length === 0 ? (
            <p className="text-muted-foreground">
              {onlyMine ? 'There is nothing new in your communities.' : 'There is nothing new yet.'} Have a look at the <Link to="/community" className={LINK}>communities</Link>.
            </p>
          ) : <ul className="space-y-4">{items.map(item => <li key={item.item_id}><FeedCard item={item} /></li>)}</ul>}
      {hasNextPage && (
        <Button variant="outline" className="w-full cursor-pointer" disabled={isFetchingNextPage} onClick={() => fetchNextPage()}>
          {isFetchingNextPage ? 'Loading…' : 'Show more'}
        </Button>
      )}
    </Section>
  );
}

/** A short list next to what is new. */
function Side({ title, all, children }: { title: string; all: { to: string; label: string }; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id}>
      <Card className="space-y-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-x-4">
          <h2 id={id} className="text-lg font-semibold">{title}</h2>
          <Link to={all.to} className="inline-flex min-h-11 items-center gap-1 text-sm font-medium text-primary-color hover:underline md:min-h-0">
            {all.label}<ChevronRight size={16} aria-hidden="true" />
          </Link>
        </div>
        {children}
      </Card>
    </section>
  );
}
const NOTE = 'text-sm text-muted-foreground';
const ROW = '-mx-2 flex items-start gap-3 rounded-lg px-2 py-2 hover:bg-muted/60';

function ComingUp() {
  const { data = [], isLoading, error } = useCalendar(today(), addDays(today(), 90));
  const events = data.filter(event => event.status !== 'cancelled' && !isEventOver(event)).slice(0, 4);
  return (
    <Side title="Coming up" all={{ to: '/calendar', label: 'My calendar' }}>
      {isLoading ? <Skeleton className="h-24" />
        : error ? <p role="alert" className="text-sm">The events could not be loaded.</p>
          : events.length === 0 ? <p className={NOTE}>No event is planned in the next three months.</p>
            : <ul>{events.map(event => <li key={event.event_id}><ComingEvent event={event} /></li>)}</ul>}
    </Side>
  );
}

function ComingEvent({ event }: { event: CalendarEvent }) {
  const day = dateOf(dayForMe(event));
  return (
    <Link to={`/events/${event.event_id}`} state={{ back: HOME }} className={ROW}>
      <span className="trust-teal flex h-12 w-12 shrink-0 flex-col items-center justify-center rounded-lg leading-none">
        <span className="text-lg font-semibold">{day.getDate()}</span>
        <span className="text-xs">{day.toLocaleDateString('en-GB', { month: 'short' })}</span>
      </span>
      <span className="min-w-0 text-sm">
        <span className="block break-words font-medium">{event.title}</span>
        <span className="block break-words text-muted-foreground">
          {timeHere(event)} · {event.community_name ?? 'All of VOCHE'}
        </span>
        {event.registration_status === 'registered' && <span className="flex items-center gap-1 text-xs font-medium text-success-color"><Check size={13} aria-hidden="true" />You are registered</span>}
      </span>
    </Link>
  );
}

function MyCommunities() {
  const { data = [], isLoading, error } = useSpaces();
  const mine = data.filter(space => space.my_status === 'active');
  return (
    <Side title="Your communities" all={{ to: '/community', label: 'All' }}>
      {isLoading ? <Skeleton className="h-24" />
        : error ? <p role="alert" className="text-sm">Your communities could not be loaded.</p>
          : mine.length === 0 ? <p className={NOTE}>You are not in a community yet. <Link to="/community" className={LINK}>Find yours</Link>.</p>
            : (
              <ul className="max-h-96 overflow-y-auto">
                {mine.map(space => (
                  <li key={space.slug}>
                    <Link to={`/community/${space.slug}`} className={`${ROW} mx-0`}>
                      <SpaceLogo space={space} className="h-9 w-9 text-[10px]" />
                      <span className="min-w-0 text-sm">
                        <span className="block break-words font-medium">{space.name}</span>
                        {space.parent_name && <span className="block break-words text-xs text-muted-foreground">In {space.parent_name}</span>}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
    </Side>
  );
}

function LatestNotifications() {
  const { data } = useNotificationFeed();
  const latest = data?.data.slice(0, 3) ?? [];
  return (
    <Side title="Notifications" all={{ to: '/notifications', label: 'All' }}>
      {latest.length === 0 ? <p className={NOTE}>There is nothing for you right now.</p> : (
        <ul>
          {latest.map(notification => (
            <li key={notification.notification_id}>
              <Link to="/notifications" className={ROW}>
                <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${notification.read ? 'bg-transparent' : 'bg-primary-color'}`} />
                <span className="min-w-0 text-sm">
                  <span className="block break-words font-medium">{!notification.read && <span className="sr-only">Unread: </span>}{notification.title}</span>
                  <span className="line-clamp-2 break-words text-muted-foreground">{notification.message}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Side>
  );
}

const placeOf = (trial: ClinicalTrial) => countriesOf(trial) || trial.location;

/** Nothing at all while there is none. */
function LatestTrials() {
  const { data: trials = [] } = useTrials({ limit: 3 });
  if (!trials.length) return null;
  return (
    <Section title="Latest clinical trials" all={{ to: '/trials', label: 'All trials' }}>
      <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {trials.slice(0, 3).map(trial => (
          <li key={trial.trial_id}>
            <Link to={`/trials/${trial.trial_id}`} className="group block h-full rounded-xl">
              <Card className="h-full space-y-2 p-5 transition-shadow group-hover:shadow-md">
                <p className="text-xs font-medium text-muted-foreground">{[trial.disease_area, trial.phase].filter(Boolean).join(' · ')}</p>
                <h3 className="line-clamp-3 break-words font-semibold leading-snug group-hover:text-primary-color">{trial.title}</h3>
                {placeOf(trial) && <p className="break-words text-sm text-muted-foreground">{placeOf(trial)}</p>}
              </Card>
            </Link>
          </li>
        ))}
      </ul>
    </Section>
  );
}
