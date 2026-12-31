import type { ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BookOpen, Calendar, Clock, FlaskConical, HeartPulse, Lock, MapPin, MessagesSquare, ShieldCheck, type LucideIcon } from 'lucide-react';
import { useSpaces } from '../../hooks/useCommunitySpaces';
import { useEvents } from '../../hooks/useEvents';
import type { Event } from '../../types/db';
import { eventDay, eventTime, isEventOver } from '../../utils/events';
import { SharedFrom } from '../community/SharedFrom';
import { SpaceCard } from '../community/SpaceCard';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { CardLink } from '../ui/CardLink';
import { Skeleton } from '../ui/skeleton';
import { LatestNews } from './LatestNews';
import { OneDoorPicture } from './OneDoorPicture';
import { Questions } from './Questions';
import { Section } from './Section';

const HOME = { path: '/', name: 'Home' };
const LINK = 'font-medium text-primary-color underline underline-offset-2';

const STEPS = [
  { title: 'Come in', text: 'Create one account. Patients, caregivers, health workers, researchers, students and organisations are all welcome.' },
  { title: 'Find your community', text: 'Each community has its own space, with its own members, rules and moderators. You can join more than one.' },
  { title: 'Take part', text: 'Ask questions, share what you know, join events and work together in groups.' },
];

const OPEN: { to: string; title: string; text: string; icon: LucideIcon; colour: string }[] = [
  { to: '/trials', title: 'Clinical trials', text: 'Search for trials and read what taking part means.', icon: FlaskConical, colour: 'trust-blue' },
  { to: '/events', title: 'Events', text: 'Webinars and conferences, and recordings of past ones.', icon: Calendar, colour: 'trust-teal' },
  { to: '/resources', title: 'Resources', text: 'Guides, toolkits and reports about health.', icon: BookOpen, colour: 'trust-purple' },
  { to: '/community', title: 'Discussions', text: 'Read what people ask and share in the open communities.', icon: MessagesSquare, colour: 'trust-coral' },
];

/** The front page for people without an account, or who are not signed in: what VOCHE is, and what is open to everyone. */
export function VisitorHome() {
  return (
    <div className="container mx-auto space-y-14 p-4 md:p-8">
      <Welcome />

      <Section title="One door, many rooms" text="VOCHE works like a building. Everyone comes in through the same door, and each health community has its own room.">
        <ol className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {STEPS.map(({ title, text }, index) => (
            <li key={title}>
              <Card className="h-full space-y-2 p-5">
                <span aria-hidden="true" className="trust-blue flex h-9 w-9 items-center justify-center rounded-full font-semibold">{index + 1}</span>
                <h3 className="font-semibold">{title}</h3>
                <p className="text-sm text-muted-foreground">{text}</p>
              </Card>
            </li>
          ))}
        </ol>
      </Section>

      <Communities />
      <LatestNews />
      <ComingEvents />

      <Section title="Look around first" text="You can use these without an account.">
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {OPEN.map(({ to, title, text, icon: Icon, colour }) => (
            <li key={to}>
              <Link to={to} className="group block h-full rounded-xl">
                <Card className="h-full space-y-3 p-5 transition-shadow group-hover:shadow-md">
                  <span className={`${colour} flex h-11 w-11 items-center justify-center rounded-xl`}><Icon size={22} aria-hidden="true" /></span>
                  <h3 className="font-semibold group-hover:text-primary-color">{title}</h3>
                  <p className="text-sm text-muted-foreground">{text}</p>
                </Card>
              </Link>
            </li>
          ))}
        </ul>
      </Section>

      <Section title="What you can count on">
        <ul className="grid grid-cols-1 gap-6 md:grid-cols-3">
          <CountOn icon={Lock} title="Your information is not for sale">
            We never sell or trade it. The <Link to="/privacy" className={LINK}>Privacy Policy</Link> says who can see what.
          </CountOn>
          <CountOn icon={ShieldCheck} title="People look after VOCHE">
            Moderators and the VOCHE Team take care of it, and every member agrees to the <Link to="/code-of-conduct" className={LINK}>Code of Conduct</Link>.
          </CountOn>
          <CountOn icon={HeartPulse} title="Support, not medical advice">
            People share what they know and have lived through. For your own health, please ask your doctor.
          </CountOn>
        </ul>
      </Section>

      <Questions />
    </div>
  );
}

function Welcome() {
  return (
    <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-brand-ink text-white shadow-md">
      <div className="relative z-10 grid grid-cols-1 items-center gap-8 p-6 md:p-12 lg:grid-cols-[minmax(0,1fr)_24rem] xl:grid-cols-[minmax(0,1fr)_28rem]">
        <div className="max-w-3xl space-y-5">
          <h1 className="text-4xl font-semibold tracking-tight md:text-5xl">One door to every health community</h1>
          <p className="text-lg leading-relaxed text-white/90">
            VOCHE is a neutral place where patients, caregivers, health workers, researchers and civil society meet, learn and act together for health equity.
          </p>
          <div className="flex flex-wrap gap-3">
            <Button asChild variant="hero" size="lg"><Link to="/signup">Create an account</Link></Button>
            <Button asChild variant="outline" size="lg" className="border-white/40 bg-transparent text-white hover:bg-white/10 hover:text-white"><Link to="/sign-in">Sign in</Link></Button>
          </div>
          <p className="text-sm text-white/80">
            Voices of Community for Health Equity. Hosted by the{' '}
            <a href="https://www.id-alliance.org/" target="_blank" rel="noreferrer" className="underline underline-offset-2">Infectious Disease Alliance</a>.
          </p>
        </div>
        <OneDoorPicture className="mx-auto w-full max-w-sm lg:max-w-none" />
      </div>
    </div>
  );
}

function Communities() {
  const { data = [], isLoading, error } = useSpaces();
  const spaces = data.filter(space => !space.parent_slug && !space.is_joint); // the others are on the page of their community
  return (
    <Section title="The communities" text="Each one decides who can read it and how people join." all={{ to: '/community', label: 'All communities' }}>
      {isLoading ? <Loading className="h-44" />
        : error ? <p role="alert" className="text-sm">The communities could not be loaded. Please try again later.</p>
          : spaces.length === 0 ? <p className="text-sm text-muted-foreground">There are no communities yet.</p>
            : <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">{spaces.slice(0, 6).map(space => <SpaceCard key={space.slug} space={space} />)}</div>}
    </Section>
  );
}

function ComingEvents() {
  const { data = [], isLoading, error } = useEvents();
  // One whose registration has closed is still coming
  const events = data.filter(event => !isEventOver(event) && event.status !== 'cancelled')
    .sort((one, other) => one.event_date.localeCompare(other.event_date)).slice(0, 3);
  return (
    <Section title="Coming events" text="Open to everyone. You need an account to register." all={{ to: '/events', label: 'All events' }}>
      {isLoading ? <Loading className="h-36" />
        : error ? <p role="alert" className="text-sm">The events could not be loaded. Please try again later.</p>
          : events.length === 0 ? <p className="text-sm text-muted-foreground">No event is planned right now. You can watch recordings of past ones.</p>
            : <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">{events.map(event => <EventCard key={event.event_id} event={event} />)}</div>}
    </Section>
  );
}

function EventCard({ event }: { event: Event }) {
  const navigate = useNavigate();
  const address = `/events/${event.event_id}`;
  return (
    <Card className="group flex cursor-pointer flex-col gap-3 p-5 transition-shadow hover:shadow-md" onClick={() => navigate(address, { state: { back: HOME } })}>
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="secondary" className="capitalize">{event.type}</Badge>
        <SharedFrom item={event} />
      </div>
      <h3 className="break-words font-semibold leading-snug group-hover:text-primary-color"><CardLink to={address} back={HOME}>{event.title}</CardLink></h3>
      <div className="mt-auto space-y-1.5 text-sm text-muted-foreground">
        <p className="flex items-center gap-2"><Calendar size={16} className="shrink-0" aria-hidden="true" />{eventDay(event).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'long', year: 'numeric' })}</p>
        <p className="flex items-center gap-2"><Clock size={16} className="shrink-0" aria-hidden="true" />{eventTime(event)}</p>
        <p className="flex items-center gap-2"><MapPin size={16} className="shrink-0" aria-hidden="true" /><span className="min-w-0 break-words">{event.location || 'Online'}</span></p>
      </div>
    </Card>
  );
}

function CountOn({ icon: Icon, title, children }: { icon: LucideIcon; title: string; children: ReactNode }) {
  return (
    <li className="flex gap-4">
      <Icon size={24} className="mt-0.5 shrink-0 text-teal-color" aria-hidden="true" />
      <div className="space-y-1">
        <h3 className="font-semibold">{title}</h3>
        <p className="text-sm text-muted-foreground">{children}</p>
      </div>
    </li>
  );
}

const Loading = ({ className }: { className: string }) => (
  <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">{[0, 1, 2].map(n => <Skeleton key={n} className={className} />)}</div>
);
