import { useState, useEffect } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Skeleton } from '../../components/ui/skeleton';
import { Card } from '../../components/ui/card';
import { CardLink } from '../../components/ui/CardLink';
import { Button } from '../../components/ui/button';
import { Badge } from '../../components/ui/badge';
import {
  Calendar, MapPin, Clock, Video, Users, Search, 
  ArrowRight, Plus, Share2, Building,
  CheckCircle2, Languages, Loader2, PlayCircle, History, type LucideIcon,
} from 'lucide-react';
import { Input } from '../../components/ui/input';
import {
  Select, SelectContent, SelectItem,
  SelectTrigger, SelectValue,
} from '../../components/ui/select';
import { PageHeader } from '../../components/ui/PageHeader';
import { SharedFrom } from '../../components/community/SharedFrom';
import { SuggestEventModal } from '../../components/events/SuggestEventModal';
import { WatchRecording } from '../../components/events/WatchRecording';
import { toast } from 'sonner';
import { apiClient } from '../../lib/apiClient';
import { EVENTS } from '../../lib/api';
import type { Event } from '../../types/db';
import { useAuthContext } from '../../contexts/AuthContext';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { useMyEventIds } from '../../hooks/useEvents';
import { eventDay, eventTime, howManyRegistered, isEventOver, isEventPassed, isFull } from '../../utils/events';
import { languageName } from '../../utils/languages';

const fetchEvents = async (): Promise<Event[]> => {
  const res = await apiClient.get(EVENTS.LIST);
  return res.data?.data ?? res.data;
};

const registerForEvent = async (id: string): Promise<void> => {
  await apiClient.post(EVENTS.REGISTER(id));
};

const cancelRegistration = async (id: string): Promise<void> => {
  await apiClient.delete(EVENTS.REGISTER(id));
};

const BACK = { path: '/events', name: 'Events' }; // also from an event that a community shared with everyone

const isCancelled = (event: Event) => event.status === 'cancelled';
const noPlaceFor = (event: Event) => isFull(event) && !event.is_registered; // whoever has a place can still give it back

type View = 'upcoming' | 'recordings' | 'past';

const VIEWS: Record<View, { label: string; heading: string; icon: LucideIcon; empty: string }> = {
  upcoming: { label: 'Upcoming', heading: 'All Upcoming Events', icon: Calendar, empty: 'There are no upcoming events right now.' },
  recordings: { label: 'Recordings', heading: 'Recordings', icon: PlayCircle, empty: 'There are no recordings yet. They appear here after an event.' },
  past: { label: 'Past events', heading: 'Past Events', icon: History, empty: 'There are no past events yet.' },
};

export default function Events() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { isAuthenticated, openAuthModal } = useAuthContext();
  const { handleError } = useErrorHandler();

  const [searchQuery, setSearchQuery] = useState('');
  const [debouncedSearchQuery, setDebouncedSearchQuery] = useState('');
  const [eventType, setEventType] = useState('all');
  // In the address, so that a link can open the recordings
  const [params, setParams] = useSearchParams();
  const asked = params.get('show') ?? '';
  const view: View = Object.keys(VIEWS).includes(asked) ? asked as View : 'upcoming';
  const [pendingEventId, setPendingEventId] = useState<string | null>(null);

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearchQuery(searchQuery);
    }, 500);
    return () => clearTimeout(handler);
  }, [searchQuery]);

  const { data: allEvents = [], isLoading, isError } = useQuery({
    queryKey: ['events'],
    queryFn: fetchEvents,
    staleTime: 5 * 60 * 1000,
  });
  // The list doesn't say which events you registered for: that comes from your own registrations
  const myEventIds = useMyEventIds();
  const events = allEvents.map(event => ({ ...event, is_registered: myEventIds.has(event.event_id) }));

  const registerMutation = useMutation({
    mutationFn: (id: string) => registerForEvent(id),
    onSuccess: (_, id) => {
      toast.success('Registration Successful', { description: 'You have been registered!' });
      queryClient.invalidateQueries({ queryKey: ['events'] });
      queryClient.invalidateQueries({ queryKey: ['event', id] });
      setPendingEventId(null);  
    },
    onError: (err: any) => {
      handleError(err, 'Registration failed. Please try again.');
      setPendingEventId(null);  
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) => cancelRegistration(id),
    onSuccess: (_, id) => {
      toast.info('Registration Cancelled');
      queryClient.invalidateQueries({ queryKey: ['events'] });
      queryClient.invalidateQueries({ queryKey: ['event', id] });
    },
    onError: (err: any) => {
      handleError(err, 'Cancellation failed. Please try again.');
    },
  });

  const handleRegister = (e: React.MouseEvent, event: Event) => {
    e.stopPropagation();
    if (!isAuthenticated) {
      openAuthModal("Sign in to your Voche account to register for events.");
      return;
    }
    if (isEventPassed(event)) {
      toast.error('Registration deadline has passed');
      return;
    }
    setPendingEventId(event.event_id);
    if (event.is_registered) {
      cancelMutation.mutate(event.event_id);
    } else {
      registerMutation.mutate(event.event_id);
    }
  };

  const handleShare = (e: React.MouseEvent, event: Event) => {
    e.stopPropagation();
    const shareUrl = `${window.location.origin}/events/${event.event_id}`;
    navigator.clipboard.writeText(shareUrl);
    toast.success('Share Link Copied', { description: `Link for ${event.title} copied to clipboard.` });
  };

  const getEventTypeColor = (type: string) => {
    switch (type) {
      case 'webinar': return 'trust-blue';
      case 'conference': return 'trust-purple';
      case 'training': return 'trust-teal';
      case 'roundtable': return 'trust-coral';
      default: return 'trust-grey';
    }
  };

  const newestFirst = (a: Event, b: Event) => b.event_date.localeCompare(a.event_date);
  const byView: Record<View, Event[]> = {
    upcoming: events.filter(event => !isEventOver(event)),
    recordings: events.filter(event => event.recording_link).sort(newestFirst),
    past: events.filter(event => isEventOver(event) && !isCancelled(event)).sort(newestFirst),
  };
  // A cancelled event stays in the list until its day, but it doesn't count
  const count = (key: View) => byView[key].filter(event => !isCancelled(event)).length;
  const featured = byView.upcoming.filter(event => !isCancelled(event)).slice(0, 3);
  const filteredEvents = byView[view].filter(event => {
    const matchesSearch =
      event.title.toLowerCase().includes(debouncedSearchQuery.toLowerCase()) ||
      (event.description || '').toLowerCase().includes(debouncedSearchQuery.toLowerCase());
    const matchesType = eventType === 'all' || event.type === eventType;
    return matchesSearch && matchesType;
  });



  if (isError) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <Card className="p-12 text-center max-w-md">
          <Calendar className="mx-auto mb-4 text-muted-foreground/30" size={48} />
          <h3 className="text-xl font-bold mb-2">Failed to load events</h3>
          <Button className="cursor-pointer" onClick={() => window.location.reload()}>Retry</Button>
        </Card>
      </div>
    );
  }

  return (
    <div className="container mx-auto p-4 md:p-8 space-y-8 animate-in fade-in duration-500">
      <PageHeader
        title="Global Events & Training"
        description="Join webinars, conferences, and training sessions from leading experts worldwide."
        badgeText={`${count('upcoming')} upcoming ${count('upcoming') === 1 ? 'event' : 'events'}`}
        action={
          isAuthenticated ? (
            <div className="flex flex-wrap gap-3">
              <SuggestEventModal>
                <Button variant="hero" className="gap-2 font-semibold transition-transform hover:scale-105 cursor-pointer">
                  <Plus size={20} className="stroke-[3px]" />
                  Suggest Event
                </Button>
              </SuggestEventModal>
              <Button asChild variant="outline" className="border-white/40 bg-transparent text-white hover:bg-white/10 hover:text-white">
                <Link to="/calendar"><Calendar /> My calendar</Link>
              </Button>
            </div>
          ) : (
            <Button
              variant="hero"
              className="gap-2 font-semibold transition-transform hover:scale-105 cursor-pointer"
              onClick={() => openAuthModal("Sign in to your Voche account to suggest events.")}
            >
              <Plus size={20} className="stroke-[3px]" />
              Suggest Event
            </Button>
          )
        }
      />

      <div className="grid grid-cols-1 min-[400px]:grid-cols-3 gap-3" role="group" aria-label="Which events to show">
        {(Object.keys(VIEWS) as View[]).map(key => {
          const { label, icon: Icon } = VIEWS[key];
          return (
            <button
              key={key}
              type="button"
              aria-pressed={view === key}
              onClick={() => setParams(key === 'upcoming' ? {} : { show: key }, { replace: true })}
              className={`flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border p-4 text-left font-semibold text-sm transition-colors cursor-pointer ${
                view === key
                  ? 'bg-primary text-primary-foreground border-primary shadow-md'
                  : 'bg-card text-card-foreground border-border/60 shadow-sm hover:bg-primary-muted hover:text-primary hover:border-primary/30'
              }`}
            >
              <Icon size={18} className="shrink-0" />
              {label}
              {!isLoading && <span className="ml-auto font-normal">{count(key)}</span>}
            </button>
          );
        })}
      </div>

      {/* Search and Filter */}
      <Card className="p-6 border-border/60 shadow-sm">
        <div className="flex flex-col md:flex-row gap-4">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
            <Input
              aria-label="Search events"
              placeholder="Search events..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-10 h-11"
            />
          </div>
          <div className="w-full md:w-48">
            <Select value={eventType} onValueChange={setEventType}>
              <SelectTrigger aria-label="Event type" className="h-11">
                <SelectValue placeholder="Event Type" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Types</SelectItem>
                <SelectItem value="webinar">Webinars</SelectItem>
                <SelectItem value="conference">Conferences</SelectItem>
                <SelectItem value="training">Training</SelectItem>
                <SelectItem value="roundtable">Roundtables</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>
      </Card>

      {/* Featured Events */}
      {view === 'upcoming' && (isLoading || featured.length > 0) && <div className="space-y-4">
        <h2 className="text-xl font-bold flex items-center gap-2">
          <Video className="text-accent" /> Featured Events
        </h2>
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          {isLoading ? (
            [...Array(3)].map((_, i) => (
              <Card key={i} className="overflow-hidden border-0 bg-card">
                <Skeleton className="h-32 w-full rounded-t-xl" />
                <div className="p-5 space-y-3">
                  <Skeleton className="h-6 w-3/4" />
                  <Skeleton className="h-4 w-1/2" />
                  <Skeleton className="h-4 w-2/3" />
                  <Skeleton className="h-4 w-1/3" />
                  <div className="flex gap-2 pt-2">
                    <Skeleton className="h-9 flex-1" />
                    <Skeleton className="h-9 w-10" />
                  </div>
                </div>
              </Card>
            ))
          ) : (
            featured.map(event => (
            <Card
              key={event.event_id}
              className="group overflow-hidden cursor-pointer hover:shadow-xl transition-all duration-300 border-border/60"
              onClick={() => navigate(`/events/${event.event_id}`, { state: { back: BACK } })}
            >
              <div className="h-32 bg-muted/50 relative overflow-hidden">
                <div className="absolute inset-0 bg-gradient-to-t from-black/60 to-transparent z-10" />
                <div className="absolute inset-0 bg-accent/10 flex items-center justify-center">
                  <Calendar size={48} className="text-accent/20 group-hover:scale-110 transition-transform duration-500" />
                </div>
                <div className="absolute bottom-3 left-3 z-20">
                  <Badge className={`${getEventTypeColor(event.type)} border-0 font-bold`}>
                    {event.type.toUpperCase()}
                  </Badge>
                </div>
              </div>
              <div className="p-5">
                <SharedFrom item={event} className="mb-2" />
                <h3 className="font-bold text-lg mb-2 line-clamp-2 group-hover:text-primary transition-colors">
                  <CardLink to={`/events/${event.event_id}`} back={BACK}>{event.title}</CardLink>
                </h3>
                <div className="space-y-2 text-sm text-muted-foreground mb-4">
                  <div className="flex items-center gap-2">
                    <Calendar size={14} className="text-accent" />
                    {eventDay(event).toLocaleDateString()} • {eventTime(event)}
                  </div>
                  <div className="flex items-center gap-2">
                    <Building size={14} />
                    {event.organizer}
                  </div>
                  <div className="flex items-center gap-2">
                    <Users size={14} />
                    {howManyRegistered(event)}
                  </div>
                </div>
                <div className="flex gap-2 pt-2">
                  <Button
                    className={`flex-1 shadow-sm transition-all cursor-pointer ${event.is_registered ? 'bg-success hover:bg-success/90 text-success-foreground' : ''}`}
                    onClick={(e) => handleRegister(e, event)}
                    disabled={pendingEventId !== null || isEventPassed(event) || noPlaceFor(event)}
                  >
                    {pendingEventId === event.event_id ? (
                      <><Loader2 className="animate-spin" /> Loading...</>
                    ) : isEventPassed(event) ? (
                      'Registration closed'
                    ) : event.is_registered ? (
                      <><CheckCircle2 /> Registered</>
                    ) : isFull(event) ? 'Full' : 'Register Now'}
                  </Button>
                  <Button variant="outline" size="icon" className="cursor-pointer" aria-label="Share this event" title="Share this event" onClick={(e) => handleShare(e, event)}>
                    <Share2 size={18} />
                  </Button>
                </div>
              </div>
              </Card>
            ))
          )}
        </div>
      </div>}

      {/* All Events List */}
      <div className="space-y-4 pt-4">
        <h2 className="text-xl font-bold">{VIEWS[view].heading}</h2>
        {view === 'upcoming' && filteredEvents.length > 0 && (
          <p className="text-sm text-muted-foreground">When you register for an event, the people who run it can see your name.</p>
        )}
        <p role="status" className="sr-only">{isLoading ? '' : `${filteredEvents.length} ${filteredEvents.length === 1 ? 'event' : 'events'} found`}</p>
        <div className="space-y-4">
          {isLoading ? (
            [...Array(3)].map((_, i) => (
              <div key={i} className="flex flex-col md:flex-row gap-4 p-4 rounded-xl bg-card shadow-none border-0">
                <Skeleton className="w-full md:w-48 h-24 rounded-lg" />
                <div className="flex-1 flex flex-col justify-between space-y-2">
                  <div className="flex justify-between">
                    <Skeleton className="h-4 w-16" />
                    <Skeleton className="h-4 w-20" />
                  </div>
                  <Skeleton className="h-6 w-1/2" />
                  <Skeleton className="h-4 w-3/4" />
                  <div className="flex gap-4 mt-3">
                    <Skeleton className="h-5 w-24" />
                    <Skeleton className="h-5 w-28" />
                  </div>
                </div>
                <div className="flex flex-col justify-center gap-2 min-w-[140px]">
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                </div>
              </div>
            ))
          ) : (
            filteredEvents.map(event => (
            <div
              key={event.event_id}
              className="flex flex-col md:flex-row gap-4 p-4 rounded-xl bg-card shadow-md hover:border-primary/20 transition-all cursor-pointer group"
              onClick={() => navigate(`/events/${event.event_id}`, { state: { back: BACK } })}
            >
              <div className="flex-shrink-0 w-full md:w-48 bg-muted/30 rounded-lg flex flex-col items-center justify-center p-4">
                <span className="text-2xl font-bold text-foreground">
                  {eventDay(event).getDate()}
                </span>
                <span className="text-sm font-semibold text-muted-foreground uppercase">
                  {eventDay(event).toLocaleDateString('en-US', { month: 'short' })}
                </span>
                <span className="text-xs text-muted-foreground mt-1">
                  {eventDay(event).getFullYear()}
                </span>
              </div>

              <div className="flex-1 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="flex flex-wrap items-center gap-2">
                      <Badge variant="outline" className="text-xs font-normal text-muted-foreground">
                        {event.type}
                      </Badge>
                      {isCancelled(event) && <Badge variant="destructive">Cancelled</Badge>}
                      <SharedFrom item={event} />
                    </span>
                    <span className="text-xs text-muted-foreground flex items-center gap-1">
                      <Clock size={12} /> {eventTime(event)}
                    </span>
                  </div>
                  <h3 className="font-bold text-lg mb-1 group-hover:text-primary transition-colors">
                    <CardLink to={`/events/${event.event_id}`} back={BACK}>{event.title}</CardLink>
                  </h3>
                  <p className="text-muted-foreground text-sm line-clamp-2">
                    {event.description || 'No description available.'}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-2 mt-3 text-xs font-medium text-muted-foreground">
                  <span className="flex items-center gap-1.5 bg-muted/40 px-2 py-1 rounded">
                    <MapPin size={12} /> {event.location || 'Online'}
                  </span>
                  <span className="flex items-center gap-1.5 bg-muted/40 px-2 py-1 rounded">
                    <Users size={12} /> {howManyRegistered(event)}
                  </span>
                  {event.language && (
                    <span className="flex items-center gap-1.5 bg-muted/40 px-2 py-1 rounded">
                      <Languages size={12} aria-label="Language" /> {languageName(event.language)}
                    </span>
                  )}
                </div>
              </div>

              <div className="flex flex-col justify-center gap-2 min-w-[140px]">
                {event.recording_link ? (
                  <WatchRecording link={event.recording_link} size="sm" className="w-full gap-2 shadow-sm" />
                ) : !isEventOver(event) && !isCancelled(event) && <Button
                  size="sm"
                  className={`w-full shadow-sm cursor-pointer ${event.is_registered ? 'bg-success hover:bg-success/90 text-success-foreground' : ''}`}
                  variant={event.is_registered ? 'default' : 'outline'}
                  onClick={(e) => handleRegister(e, event)}
                  disabled={pendingEventId !== null || isEventPassed(event) || noPlaceFor(event)}
                >
                  {pendingEventId === event.event_id ? (
                    <><Loader2 className="animate-spin" /> Loading...</>
                  ) : isEventPassed(event) ? (
                    'Registration closed'
                  ) : event.is_registered ? (
                    <><CheckCircle2 /> Registered</>
                  ) : isFull(event) ? 'Full' : 'Register'}
                </Button>}
                <Button
                  variant="ghost"
                  size="sm"
                  className="w-full text-muted-foreground cursor-pointer"
                  onClick={(e) => { e.stopPropagation(); navigate(`/events/${event.event_id}`, { state: { back: BACK } }); }}
                >
                  Details <ArrowRight size={14} className="ml-1" />
                </Button>
              </div>
            </div>
          ))
        )}
        </div>
      </div>

      {/* Empty state */}
      {!isLoading && filteredEvents.length === 0 && (
        <Card className="p-16 text-center">
          <Calendar size={48} className="mx-auto mb-4 text-muted-foreground opacity-20" />
          <h3 className="text-lg font-bold mb-2">Nothing to show here</h3>
          <p className="text-sm text-muted-foreground">
            {byView[view].length === 0 ? VIEWS[view].empty : 'Try adjusting your search or filters.'}
          </p>
        </Card>
      )}
    </div>
  );
}