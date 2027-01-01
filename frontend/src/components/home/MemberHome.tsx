import { useId, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight, Bell, BookOpen, Calendar, CalendarDays, Check, ChevronRight, Contact, Handshake, Heart, MessageSquare, PenLine, Send, Shapes, Signpost, Users,
  type LucideIcon,
} from 'lucide-react';
import { useCalendar, useFeed } from '../../hooks/useHome';
import { useUnreadMessages } from '../../hooks/useMessaging';
import { useNotificationFeed } from '../../hooks/useNotifications';
import { useTrials } from '../../hooks/useTrials';
import type { CalendarEvent } from '../../services/homeService';
import type { ClinicalTrial, User, UserType } from '../../types/db';
import { count } from '../../utils/count';
import { addDays, dateOf, shortDay, today } from '../../utils/days';
import { dayForMe, isEventOver, timeHere } from '../../utils/events';
import { countriesOf } from '../../utils/trials';
import { SpaceLogo } from '../community/SpaceLogo';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { Skeleton } from '../ui/skeleton';
import { Band, BandTitle, FRAME } from './Band';
import { DayLeaf } from './DayLeaf';
import { FeedCard } from './FeedCard';
import { MyDoors, useMyCommunities } from './MyDoors';
import { StartPanel, type StartLink } from './StartPanel';

const HOME = { path: '/', name: 'Home' };
const LINK = 'font-medium text-primary-color underline underline-offset-2';

const GUIDES: StartLink = { to: '/guides', title: 'Guides', text: 'Clinical trials in plain words', icon: Signpost, colour: 'trust-blue' };
const EVENTS: StartLink = { to: '/events', title: 'Events', text: 'Webinars and conferences', icon: Calendar, colour: 'trust-teal' };
const PEOPLE: StartLink = { to: '/directory', title: 'People directory', text: 'Find other members', icon: Contact, colour: 'trust-purple' };
const TOPICS: StartLink = { to: '/topics', title: 'Topics', text: 'One page for each condition', icon: Shapes, colour: 'trust-coral' };

const FOR_PATIENTS: StartLink[] = [
  { to: '/patientdashboard?tab=saved', title: 'Saved trials', text: 'The ones you keep', icon: Heart, colour: 'trust-coral' },
  GUIDES,
  { to: '/community', title: 'Communities', text: 'Ask, and share what helps', icon: Users, colour: 'trust-purple' },
  { to: '/requests', title: 'Requests', text: 'Help with what you know', icon: Handshake, colour: 'trust-teal' },
];
const FOR_ORGANISERS: StartLink[] = [
  { to: '/requests/new', title: 'Post a request', text: 'Find people, partners or advice', icon: PenLine, colour: 'trust-coral' },
  { to: '/requests', title: 'Requests', text: 'See where you can help', icon: Handshake, colour: 'trust-blue' },
  EVENTS, PEOPLE,
];
/** What people come for most, by what they said they are. */
const START: Partial<Record<UserType, StartLink[]>> = {
  patient: FOR_PATIENTS,
  caregiver: FOR_PATIENTS,
  healthcare_professional: [
    { to: '/hcpdashboard?tab=referrals', title: 'Patient referrals', text: 'Tell a trial team about a patient', icon: Send, colour: 'trust-coral' },
    { to: '/resources', title: 'Resources', text: 'Toolkits, reports and videos', icon: BookOpen, colour: 'trust-blue' },
    EVENTS, PEOPLE,
  ],
  researcher: FOR_ORGANISERS,
  civil_society: FOR_ORGANISERS,
  policymaker: FOR_ORGANISERS,
  industry: FOR_ORGANISERS,
};
const FOR_EVERYONE = [TOPICS, GUIDES, EVENTS, PEOPLE];

/** The front page of someone who is signed in: their communities, what is new for them, and what is coming. */
export function MemberHome({ user }: { user: User }) {
  return (
    <>
      <div className="overflow-hidden bg-brand-ink text-white">
        <div className={`${FRAME} grid grid-cols-1 items-center gap-10 pb-32 pt-10 md:pb-40 md:pt-14 lg:grid-cols-[minmax(0,1fr)_29rem] xl:grid-cols-[minmax(0,1fr)_32rem]`}>
          <div className="space-y-6">
            <h1 className="text-balance break-words text-4xl font-semibold leading-tight tracking-tight md:text-5xl">
              Hi, <span className="text-brand-aqua">{user.display_name || 'there'}</span>!
            </h1>
            <ForYou />
          </div>
          <MyDoors />
        </div>
      </div>
      <StartPanel title="What would you like to do?" text="Look for a trial, or go straight to one of these." links={START[user.user_type] ?? FOR_EVERYONE} />

      <div className={`${FRAME} grid grid-cols-1 items-start gap-x-12 gap-y-12 py-12 md:py-16 lg:grid-cols-[minmax(0,1fr)_22rem]`}>
        <Feed />
        <div className="space-y-6">
          <ComingUp />
          <LatestNotifications />
          <MoreCommunities />
        </div>
      </div>
      <LatestTrials />
    </>
  );
}

/** The next three months, without what is over or cancelled. */
function useComingEvents() {
  const { data = [], isLoading, error } = useCalendar(today(), addDays(today(), 90));
  return { events: data.filter(event => event.status !== 'cancelled' && !isEventOver(event)), isLoading, error };
}

/** What is waiting for this member, in one look. */
function ForYou() {
  const { data: messages } = useUnreadMessages();
  const { data: feed } = useNotificationFeed();
  const next = useComingEvents().events.find(event => event.registration_status === 'registered');
  const unread = messages?.unread ?? 0;
  const news = feed?.unread_count ?? 0;
  const waits = unread > 0 || news > 0 || !!next;
  return (
    <div className="space-y-4">
      <p className="text-lg text-white/90 md:text-xl">{waits ? 'This is waiting for you:' : 'You have seen everything. Here is what is going on.'}</p>
      {waits && (
        <ul className="flex flex-wrap gap-2.5">
          {unread > 0 && <Waiting to="/messages" icon={MessageSquare}>{count(unread, 'unread message')}</Waiting>}
          {news > 0 && <Waiting to="/notifications" icon={Bell}>{count(news, 'new notification')}</Waiting>}
          {next && <Waiting to={`/events/${next.event_id}`} icon={CalendarDays}>{shortDay(dayForMe(next))}: {next.title}</Waiting>}
        </ul>
      )}
    </div>
  );
}

const Waiting = ({ to, icon: Icon, children }: { to: string; icon: LucideIcon; children: ReactNode }) => (
  <li className="max-w-full">
    <Link to={to} state={{ back: HOME }} className="inline-flex min-h-11 max-w-full items-center gap-2.5 rounded-3xl bg-white/10 px-4 py-2 font-medium hover:bg-white/20">
      <Icon size={18} className="shrink-0 text-brand-aqua" aria-hidden="true" /><span className="min-w-0 break-words">{children}</span>
    </Link>
  </li>
);

function Feed() {
  const [onlyMine, setOnlyMine] = useState(false);
  const { data, isLoading, error, hasNextPage, isFetchingNextPage, fetchNextPage } = useFeed(onlyMine);
  // Something new in the meantime moves the others to the next page, so one can come twice
  const items = [...new Map(data?.pages.flatMap(page => page.data).map(item => [item.item_id, item])).values()];
  return (
    <section aria-labelledby="what-is-new" className="space-y-6">
      <BandTitle id="what-is-new" title="What is new" text="From your communities, and for all of VOCHE." all={{ to: '/news', label: 'All news' }} />
      <div className="flex flex-wrap gap-2" role="group" aria-label="What to show">
        {[{ mine: false, label: 'Everything' }, { mine: true, label: 'Only my communities' }].map(({ mine, label }) => (
          <Button key={label} size="sm" variant={onlyMine === mine ? 'default' : 'outline'} aria-pressed={onlyMine === mine} className="min-h-10 cursor-pointer rounded-full px-4" onClick={() => setOnlyMine(mine)}>
            {label}
          </Button>
        ))}
      </div>
      {isLoading ? <div className="space-y-4">{[0, 1, 2].map(n => <Skeleton key={n} className="h-36 rounded-2xl" />)}</div>
        : error ? <p role="alert">What is new could not be loaded. Please try again later.</p>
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
    </section>
  );
}

/** A short list next to what is new. colour: a pair from index.css */
function Side({ title, icon: Icon, colour, all, children }: { title: string; icon: LucideIcon; colour: string; all: { to: string; label: string }; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id}>
      <Card className="overflow-hidden rounded-2xl">
        <div className={`${colour} flex items-center gap-2.5 px-5 py-3.5`}>
          <Icon size={20} className="shrink-0" aria-hidden="true" />
          <h2 id={id} className="text-lg font-semibold">{title}</h2>
        </div>
        <div className="space-y-2 p-5 pb-3">
          {children}
          <Link to={all.to} className="inline-flex min-h-11 items-center gap-1 text-sm font-medium text-primary-color hover:underline">
            {all.label}<ChevronRight size={16} aria-hidden="true" />
          </Link>
        </div>
      </Card>
    </section>
  );
}
const NOTE = 'text-sm text-muted-foreground';
const ROW = '-mx-2 flex items-start gap-3 rounded-lg px-2 py-2 hover:bg-muted/60';

function ComingUp() {
  const { events, isLoading, error } = useComingEvents();
  return (
    <Side title="Coming up" icon={CalendarDays} colour="trust-teal" all={{ to: '/calendar', label: 'My calendar' }}>
      {isLoading ? <Skeleton className="h-24" />
        : error ? <p role="alert" className="text-sm">The events could not be loaded.</p>
          : events.length === 0 ? <p className={NOTE}>No event is planned in the next three months.</p>
            : <ul>{events.slice(0, 4).map(event => <li key={event.event_id}><ComingEvent event={event} /></li>)}</ul>}
    </Side>
  );
}

function ComingEvent({ event }: { event: CalendarEvent }) {
  return (
    <Link to={`/events/${event.event_id}`} state={{ back: HOME }} className={ROW}>
      <DayLeaf day={dateOf(dayForMe(event))} small />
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

/** Those without a door at the top of the page, if there are any. */
function MoreCommunities() {
  const { rest } = useMyCommunities();
  if (!rest.length) return null;
  return (
    <Side title="More of your communities" icon={Users} colour="trust-purple" all={{ to: '/community', label: 'All communities' }}>
      <ul className="max-h-96 overflow-y-auto">
        {rest.map(space => (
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
    </Side>
  );
}

function LatestNotifications() {
  const { data } = useNotificationFeed();
  const latest = data?.data.slice(0, 3) ?? [];
  return (
    <Side title="Notifications" icon={Bell} colour="trust-coral" all={{ to: '/notifications', label: 'All notifications' }}>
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
    <Band title="Latest clinical trials" all={{ to: '/trials', label: 'All trials' }} className="-mb-12 bg-brand-tint dark:bg-[#10233f]">
      <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {trials.slice(0, 3).map(trial => (
          <li key={trial.trial_id}>
            <Link to={`/trials/${trial.trial_id}`} className="group flex h-full flex-col rounded-2xl bg-card p-6 shadow-sm transition-shadow hover:shadow-lg">
              <span className="text-sm font-medium text-muted-foreground">{[trial.disease_area, trial.phase].filter(Boolean).join(' · ')}</span>
              <h3 className="mt-2 line-clamp-3 break-words text-lg font-semibold leading-snug group-hover:text-primary-color">{trial.title}</h3>
              <span className="mt-auto flex items-end justify-between gap-4 pt-5 text-sm text-muted-foreground">
                <span className="min-w-0 break-words">{placeOf(trial)}</span>
                <ArrowRight size={20} className="shrink-0 text-primary-color transition-transform group-hover:translate-x-1" aria-hidden="true" />
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Band>
  );
}
