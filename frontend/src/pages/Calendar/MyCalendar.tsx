import { useState } from 'react';
import { Link } from 'react-router-dom';
import { CalendarX2, Check, ChevronLeft, ChevronRight, Globe, LogIn, MapPin, Users, type LucideIcon } from 'lucide-react';
import { CalendarLinkDialog } from '../../components/calendar/CalendarLinkDialog';
import { MonthGrid } from '../../components/calendar/MonthGrid';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { CardLink } from '../../components/ui/CardLink';
import { PageHeader } from '../../components/ui/PageHeader';
import { Skeleton } from '../../components/ui/skeleton';
import { useAuthContext } from '../../contexts/AuthContext';
import { useCalendar } from '../../hooks/useHome';
import type { CalendarEvent } from '../../services/homeService';
import { addDays, addMonths, longDay, monthDays, monthName, myTimeZone, shortDay, today } from '../../utils/days';
import { dayForMe, timeHere } from '../../utils/events';

const BACK = { path: '/calendar', name: 'My calendar' };

type Look = 'registered' | 'mine' | 'all' | 'cancelled';
const LOOKS: Record<Look, { label: string; icon: LucideIcon; tone: string }> = {
  registered: { label: 'You are registered', icon: Check, tone: 'trust-teal' },
  mine: { label: 'From your communities', icon: Users, tone: 'trust-blue' },
  all: { label: 'For all of VOCHE', icon: Globe, tone: 'trust-purple' },
  cancelled: { label: 'Cancelled', icon: CalendarX2, tone: 'trust-grey' },
};
const lookOf = (event: CalendarEvent): Look =>
  event.status === 'cancelled' ? 'cancelled' : event.registration_status === 'registered' ? 'registered' : event.in_my_communities ? 'mine' : 'all';

const FILTERS: { label: string; fits: (event: CalendarEvent) => boolean }[] = [
  { label: 'All events', fits: () => true },
  { label: 'My communities', fits: event => event.in_my_communities },
  { label: 'I am registered', fits: event => event.registration_status === 'registered' },
];

/** /calendar: the events of the communities someone is in, and those for all of VOCHE. */
export default function MyCalendar() {
  const { isAuthenticated, isChecking, openAuthModal } = useAuthContext();
  return (
    <div className="container mx-auto space-y-6 p-4 md:p-8">
      <PageHeader
        title="My calendar"
        description="The events of your communities, and the events for everyone on VOCHE."
        action={isAuthenticated && <CalendarLinkDialog />}
      />
      {isAuthenticated ? <Month /> : isChecking ? <Skeleton className="h-96" /> : (
        <Card className="space-y-3 p-8 text-center">
          <p className="text-lg font-semibold">Sign in to see your calendar</p>
          <p className="mx-auto max-w-xl text-muted-foreground">It has the events of the communities you are in. The events for everyone are on the page <Link to="/events" className="font-medium text-primary-color underline underline-offset-2">Events</Link>.</p>
          <Button className="cursor-pointer" onClick={() => openAuthModal('Sign in to your Voche account to see your calendar.')}><LogIn /> Sign in</Button>
        </Card>
      )}
    </div>
  );
}

function Month() {
  const [day, setDay] = useState(today);
  const [filter, setFilter] = useState(FILTERS[0]);
  const month = day.slice(0, 7);
  const days = monthDays(month);
  // Four more weeks, for what is coming up
  const { data, isLoading, isPlaceholderData, error } = useCalendar(days[0], addDays(days[days.length - 1], 28));

  if (isLoading) return <Skeleton className="h-96" />;
  if (error || !data) return <p role="alert">Your calendar could not be loaded. Please try again later.</p>;

  const events = data.filter(filter.fits);
  const on = (d: string) => events.filter(event => dayForMe(event) === d);
  const coming = events.filter(event => dayForMe(event) > day && event.status !== 'cancelled').slice(0, 5);
  const turn = (count: number) => {
    const start = addMonths(`${month}-01`, count);
    setDay(today().startsWith(start.slice(0, 7)) ? today() : start);
  };
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" className="h-11 w-11 cursor-pointer p-0" onClick={() => turn(-1)} aria-label="The month before"><ChevronLeft /></Button>
          <Button variant="outline" size="sm" className="h-11 w-11 cursor-pointer p-0" onClick={() => turn(1)} aria-label="The next month"><ChevronRight /></Button>
          <h2 className="min-w-40 px-1 text-xl font-semibold" aria-live="polite">{monthName(`${month}-01`)}</h2>
          {day !== today() && <Button variant="outline" size="sm" className="h-11 cursor-pointer" onClick={() => setDay(today())}>Today</Button>}
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="What to show">
          {FILTERS.map(option => (
            <Button key={option.label} size="sm" variant={option === filter ? 'default' : 'outline'} aria-pressed={option === filter} className="min-h-10 cursor-pointer" onClick={() => setFilter(option)}>
              {option.label}
            </Button>
          ))}
        </div>
      </div>

      <div className={`grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px] ${isPlaceholderData ? 'opacity-60' : ''}`} aria-busy={isPlaceholderData}>
        <div className="space-y-3">
          <MonthGrid
            month={month} chosen={day} onChoose={setDay}
            itemsOn={d => on(d).map(event => ({ key: event.event_id, title: `${event.status === 'cancelled' ? 'Cancelled: ' : ''}${event.title}`, ...LOOKS[lookOf(event)] }))}
          />
          <ul className="flex flex-wrap gap-2" aria-label="What the colours mean">
            {Object.values(LOOKS).map(look => <li key={look.label}><Mark look={look} /></li>)}
          </ul>
          <p className="text-sm text-muted-foreground">Times are in your time zone, {myTimeZone()}.</p>
        </div>

        <div className="space-y-6">
          <section className="space-y-3">
            <h3 className="text-lg font-semibold" aria-live="polite">{longDay(day)}{day === today() && ' · today'}</h3>
            {on(day).length === 0 ? <p className="text-muted-foreground">{isPlaceholderData ? 'Loading…' : 'Nothing on this day.'}</p>
              : <ul className="space-y-3">{on(day).map(event => <li key={event.event_id}><EventOfDay event={event} /></li>)}</ul>}
          </section>
          {coming.length > 0 && (
            <section className="space-y-2">
              <h3 className="font-semibold">{day === today() ? 'Coming up' : 'After that'}</h3>
              <ul className="-mx-2 space-y-1">
                {coming.map(event => {
                  const { icon: Icon, tone } = LOOKS[lookOf(event)];
                  return (
                    <li key={event.event_id}>
                      <button type="button" onClick={() => setDay(dayForMe(event))} className="flex w-full cursor-pointer items-start gap-3 rounded-lg px-2 py-2 text-left hover:bg-muted/60">
                        <span className={`mt-0.5 shrink-0 rounded-md p-1.5 ${tone}`}><Icon size={14} aria-hidden="true" /></span>
                        <span className="min-w-0 text-sm">
                          <span className="block break-words font-medium">{event.title}</span>
                          <span className="block text-muted-foreground">{shortDay(dayForMe(event))} · {timeHere(event)}</span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
        </div>
      </div>
    </>
  );
}

const Mark = ({ look: { icon: Icon, label, tone } }: { look: (typeof LOOKS)[Look] }) => (
  <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}><Icon size={13} aria-hidden="true" />{label}</span>
);

function EventOfDay({ event }: { event: CalendarEvent }) {
  return (
    <Card className="space-y-2 p-4">
      <Mark look={LOOKS[lookOf(event)]} />
      <h4 className="break-words font-semibold leading-snug hover:text-primary-color"><CardLink to={`/events/${event.event_id}`} back={BACK}>{event.title}</CardLink></h4>
      <p className="text-sm">{timeHere(event)} · <span className="capitalize">{event.type}</span></p>
      <p className="break-words text-sm text-muted-foreground">{event.community_name ? `From ${event.community_name}` : 'For all of VOCHE'}</p>
      <p className="flex items-start gap-1.5 text-sm text-muted-foreground"><MapPin size={15} className="mt-0.5 shrink-0" aria-hidden="true" /><span className="min-w-0 break-words">{event.location || 'Online'}</span></p>
    </Card>
  );
}
