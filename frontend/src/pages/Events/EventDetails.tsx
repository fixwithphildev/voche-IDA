import { useEffect, useRef, useState } from 'react';
import { Link, useParams, useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Skeleton } from '../../components/ui/skeleton';
import { Badge } from '../../components/ui/badge';
import {
  Calendar,
  Clock,
  MapPin,
  Users,
  Video,
  Building,
  ArrowLeft,
  Ban,
  Pencil,
  Share2,
  CheckCircle2,
  PlayCircle,
  Plus
} from 'lucide-react';
import { PageHeader } from '../../components/ui/PageHeader';
import { toast } from 'sonner';
import { useAuthContext } from '../../contexts/AuthContext';
import { ShareWithCommunities } from '../../components/community/ShareWithCommunities';
import { AddToCalendar } from '../../components/events/AddToCalendar';
import { CancelEventModal } from '../../components/events/CancelEventModal';
import { ChangeEventModal } from '../../components/events/ChangeEventModal';
import { RecordingModal } from '../../components/events/RecordingModal';
import { WatchRecording } from '../../components/events/WatchRecording';
import {
  canBePlanned, canHaveRecording, eventDay, eventTime, isEventOver, isEventPassed, siteName, timeForMe,
} from '../../utils/events';
import type { Event } from '../../types/db';

import {
  useEventById,
  useRegisterEvent,
  useCancelRegistration,
  useRemoveRecording
} from '../../hooks/useEvents';
import { useBackTo } from '../../hooks/useBackTo';
import { usePageTitle } from '../../utils/pageTitle';

/** Who runs the event: the VOCHE Team, and in a community also its moderators. */
const whoRunsIt = (event: Event) => (event.community_slug ? 'the moderators and the VOCHE Team' : 'the VOCHE Team');

/** Where to watch it. Those who run the event add the link here. */
function RecordingCard({ event }: { event: Event }) {
  const [sure, setSure] = useState(false);
  const remove = useRemoveRecording(event.event_id);
  const link = event.recording_link;
  const box = useRef<HTMLDivElement>(null);
  const linkBefore = useRef(link);

  // The button someone just used is replaced by others: keep the keyboard here, not at the top of the page
  useEffect(() => {
    if (linkBefore.current === link) return;
    linkBefore.current = link;
    setSure(false);
    const timer = setTimeout(() => {
      if (document.activeElement === document.body) box.current?.focus({ preventScroll: true });
    }, 300);
    return () => clearTimeout(timer);
  }, [link]);

  if (!link) {
    if (!event.can_change || !canHaveRecording(event)) return null;
    return (
      <Card ref={box} tabIndex={-1} className="p-6 border-dashed shadow-none flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="font-bold">Is there a recording?</h2>
          <p className="text-sm text-muted-foreground">Add the link, and {event.community_name ? `the people in ${event.community_name}` : 'everyone'} can watch it here. Only {whoRunsIt(event)} can see this box.</p>
        </div>
        <RecordingModal event={event}>
          <Button className="gap-2 shrink-0 cursor-pointer"><Plus size={16} /> Add recording</Button>
        </RecordingModal>
      </Card>
    );
  }
  return (
    <Card ref={box} tabIndex={-1} className="p-6 border-border/60 shadow-sm space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="min-w-0">
          <h2 className="text-xl font-bold flex items-center gap-2"><PlayCircle className="text-accent" /> Recording</h2>
          <p className="text-sm text-muted-foreground mt-1">The video opens on {siteName(link)}, in a new tab.</p>
        </div>
        <WatchRecording link={link} size="lg" className="gap-2 font-semibold shrink-0" />
      </div>
      {event.can_change && (
        <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
          <span className="text-sm text-muted-foreground mr-auto">For {whoRunsIt(event)}</span>
          {sure ? (
            <>
              <Button size="sm" variant="destructive" className="cursor-pointer" disabled={remove.isPending} onClick={() => remove.mutate()}>Yes, remove it</Button>
              <Button size="sm" variant="outline" className="cursor-pointer" autoFocus onClick={() => setSure(false)}>Keep it</Button>
            </>
          ) : (
            <>
              <RecordingModal event={event}>
                <Button size="sm" variant="outline" className="cursor-pointer">Change link</Button>
              </RecordingModal>
              <Button size="sm" variant="ghost" className="cursor-pointer" onClick={() => setSure(true)}>Remove</Button>
            </>
          )}
        </div>
      )}
    </Card>
  );
}

/** For those who run the event: correct it, or call it off. */
function TeamCard({ event, onCancelled }: { event: Event; onCancelled: () => void }) {
  if (event.status === 'cancelled' || (event.approval_status ?? 'approved') !== 'approved') return null;
  return (
    <Card className="p-4 border-dashed shadow-none flex flex-wrap items-center gap-2">
      <span className="text-sm text-muted-foreground mr-auto pl-2">For {whoRunsIt(event)}</span>
      <ChangeEventModal event={event}>
        <Button size="sm" variant="outline" className="gap-2 cursor-pointer"><Pencil size={14} /> Change event</Button>
      </ChangeEventModal>
      {!isEventOver(event) && (
        <CancelEventModal event={event} onCancelled={onCancelled}>
          <Button size="sm" variant="ghost" className="gap-2 cursor-pointer"><Ban size={14} /> Cancel event</Button>
        </CancelEventModal>
      )}
    </Card>
  );
}

/** Takes the keyboard when the button that cancelled the event has just disappeared. */
function CancelledCard({ reason, takeFocus }: { reason?: string | null; takeFocus: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!takeFocus) return;
    const timer = setTimeout(() => box.current?.focus(), 300);
    return () => clearTimeout(timer);
  }, [takeFocus]);
  return (
    <Card ref={box} tabIndex={-1} className="p-6 border-destructive/40 bg-destructive/5 shadow-none flex items-start gap-4">
      <Ban className="text-destructive shrink-0 mt-0.5" size={24} />
      <div className="min-w-0">
        <h2 className="text-xl font-bold">This event is cancelled</h2>
        {reason && <p className="mt-1 whitespace-pre-line break-words">{reason}</p>}
      </div>
    </Card>
  );
}

/** How to get in. The server only sends the link to people who may join. */
function JoinOnline({ event, isRegistered }: { event: Event; isRegistered: boolean }) {
  if (!canBePlanned(event) || !event.is_online) return null;
  const link = event.virtual_link;
  if (!link) {
    return (
      <p className="text-sm text-muted-foreground mb-4">
        {isEventPassed(event)
          ? 'This event is online. Only people who registered can join.'
          : 'This event is online. You get the link to join when you register.'}
      </p>
    );
  }
  return (
    <div className="mb-4 space-y-2">
      <Button asChild size="lg" variant={isRegistered ? 'default' : 'outline'} className="w-full gap-2 font-bold">
        <a href={link} target="_blank" rel="noopener noreferrer">
          <Video size={18} /> Join the event
          <span className="sr-only"> (opens in a new tab)</span>
        </a>
      </Button>
      <p className="text-xs text-muted-foreground">
        It opens on {siteName(link)}, in a new tab.{' '}
        {isRegistered
          ? 'Please keep the link to yourself: it is only for people who registered.'
          : 'You see it because you suggested this event or help to run it. Others get it when they register.'}
      </p>
    </div>
  );
}

export default function EventDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { isAuthenticated, openAuthModal } = useAuthContext();

  const { data: event, isLoading, isError } = useEventById(id);
  usePageTitle(event?.title);
  const back = useBackTo(event?.community_slug
    ? { path: `/community/${event.community_slug}?tab=events`, name: event.community_name ?? 'the community' } : { path: '/events', name: 'Events' });
  const registerMutation = useRegisterEvent(id);
  const cancelMutation = useCancelRegistration(id);
  const [justCancelled, setJustCancelled] = useState(false);

  const isRegistered = !!event?.registration_status;

  // Loading state
  if (isLoading) {
    return (
      <div className="container mx-auto p-4 md:p-8 space-y-6">
        <Skeleton className="h-9 w-32" />
        <div className="grid lg:grid-cols-3 gap-8">
          <div className="lg:col-span-2 space-y-6">
            <Skeleton className="h-12 w-3/4 animate-pulse" />
            <Skeleton className="h-[360px] w-full" />
            <Skeleton className="h-48 w-full" />
          </div>
          <div className="space-y-6">
            <Skeleton className="h-56 w-full" />
            <Skeleton className="h-40 w-full" />
          </div>
        </div>
      </div>
    );
  }

  // Error 
  if (isError || !event) {
    return (
      <div className="container mx-auto p-8 text-center">
        <h1 className="text-2xl font-bold mb-4">Event not found</h1>
        {!isAuthenticated && <p className="mb-6 text-muted-foreground">If it is an event of your community, sign in first.</p>}
        <Button onClick={() => navigate('/events')} className="cursor-pointer">Return to Events</Button>
      </div>
    );
  }

  const handleRegister = () => {
    if (!isAuthenticated) {
      openAuthModal("Sign in to your Voche account to register for events.");
      return;
    }
    if (isEventPassed(event)) {
      toast.error('Registration deadline has passed');
      return;
    }
    if (isRegistered) {
      cancelMutation.mutate();
    } else {
      registerMutation.mutate();
    }
  };

  const handleShare = () => {
    navigator.clipboard.writeText(window.location.href);
    toast.success('Link Copied', {
      description: 'Event link copied to clipboard.'
    });
  };

  const locationText =
    event.location || (event.type === 'webinar' ? 'Online' : 'Global');

  const distanceText = event.timezone ?? 'Online';
  const cancelled = event.status === 'cancelled';
  const over = isEventOver(event);
  const myTime = timeForMe(event);

  return (
    <div className="container mx-auto p-4 md:p-8 space-y-8 animate-in fade-in duration-500">
      <Button
        variant="ghost"
        onClick={() => navigate(back.path)}
        className="mb-4 h-auto whitespace-normal pl-0 text-left hover:pl-2 transition-all cursor-pointer"
      >
        <ArrowLeft size={16} className="mr-2 shrink-0" /> Back to {back.name}
      </Button>

      <PageHeader
        title={event.title}
        description={event.description}
        badgeText={`${event.type} • ${distanceText}`}
        action={canBePlanned(event) ? <AddToCalendar event={event} /> : undefined}
      />

      <div className="grid lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-8 min-w-0">
          {cancelled && <CancelledCard reason={event.cancel_reason} takeFocus={justCancelled} />}
          {event.approval_status === 'pending' && (
            <Card className="p-4 border-dashed shadow-none text-sm" role="status">
              <p className="font-semibold">Waiting for approval</p>
              <p className="text-muted-foreground">Until then, only {whoRunsIt(event)} and the person who suggested it can see it.</p>
            </Card>
          )}
          {event.can_change && <TeamCard event={event} onCancelled={() => setJustCancelled(true)} />}
          <RecordingCard event={event} />
          <Card className="p-8 border-border/60 shadow-sm">
            <h2 className="text-xl font-bold mb-6 flex items-center gap-2">
              <Building className="text-accent" />
              Event Details
            </h2>
            {event.community_slug && (
              <p className="-mt-3 mb-6 text-sm text-muted-foreground">
                An event of <Link to={`/community/${event.community_slug}`} className="text-primary-color underline">{event.community_name}</Link>
              </p>
            )}

            <div className="grid md:grid-cols-2 gap-6 mb-8">
              <div className="space-y-4">
                <div className="flex items-start gap-4 p-4 rounded-xl border border-border bg-muted/50">
                  <Calendar className="text-coral-text mt-0.5 shrink-0" size={22} />
                  <div>
                    <h3 className="font-semibold text-sm text-foreground">Date</h3>
                    <p className="text-foreground text-sm font-semibold mt-0.5">
                      {eventDay(event).toLocaleDateString(undefined, { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-4 p-4 rounded-xl border border-border bg-muted/50">
                  <Clock className="text-muted-foreground mt-0.5 shrink-0" size={22} />
                  <div>
                    <h3 className="font-semibold text-sm text-foreground">Time</h3>
                    <p className="text-foreground text-sm font-semibold mt-0.5">
                      {eventTime(event)}
                    </p>
                    {myTime && <p className="text-sm text-muted-foreground mt-0.5">Where you are: {myTime}</p>}
                  </div>
                </div>
              </div>

              <div className="space-y-4">
                <div className="flex items-start gap-4 p-4 rounded-xl border border-border bg-muted/50">
                  <MapPin className="text-teal-color mt-0.5 shrink-0" size={22} />
                  <div>
                    <h3 className="font-semibold text-sm text-foreground">Location</h3>
                    <p className="text-foreground text-sm font-semibold mt-0.5">{locationText}</p>
                  </div>
                </div>

                <div className="flex items-start gap-4 p-4 rounded-xl border border-border bg-muted/50">
                  <Users className="text-purple-color mt-0.5 shrink-0" size={22} />
                  <div>
                    <h3 className="font-semibold text-sm text-foreground">Organizer</h3>
                    <p className="text-foreground text-sm font-semibold mt-0.5">
                      {event.organizer}
                    </p>
                  </div>
                </div>
              </div>
            </div>

            <p className="text-muted-foreground leading-relaxed">
              {event.description}
            </p>

            <div className="mt-6 flex flex-wrap gap-2">
              {event.tags?.map(tag => (
                <Badge key={tag}>#{tag}</Badge>
              ))}
            </div>
          </Card>
        </div>

        {/* Sidebar */}
        <div className="space-y-6">
          <Card className="p-6 border-border/60 shadow-sm sticky top-24">
            <h2 className="font-bold mb-4">{cancelled ? 'Registration' : over ? 'This event is over' : 'Registration Status'}</h2>

            {cancelled ? (
              <p className="text-sm text-muted-foreground mb-4">
                {isRegistered ? "You were registered. You don't need to do anything." : 'Nobody can register any more.'}
              </p>
            ) : over ? (
              <p className="text-sm text-muted-foreground mb-4">
                {event.recording_link
                  ? 'You can still watch the recording.'
                  : isRegistered
                    ? 'You were registered. If we add a recording, we will tell you.'
                    : 'There is no recording yet.'}
              </p>
            ) : isRegistered ? (
              <div className="text-center p-5 bg-success/5 border border-success/30 rounded-xl mb-4 text-success">
                <CheckCircle2 className="mx-auto mb-2 text-success" size={28} />
                <p className="text-sm font-bold">
                  You are registered
                </p>
                <p className="text-xs opacity-80 mt-1">
                  We look forward to seeing you there!
                </p>
              </div>
            ) : isEventPassed(event) ? (
              <Button className="w-full mb-4 cursor-pointer bg-secondary text-secondary-foreground hover:bg-secondary font-bold py-6 text-base rounded-xl" disabled>
                Registration closed
              </Button>
            ) : (
              <Button 
                className="w-full mb-4 cursor-pointer font-bold shadow-md py-6 text-base rounded-xl" 
                onClick={handleRegister}
              >
                Register Now
              </Button>
            )}

            <JoinOnline event={event} isRegistered={isRegistered} />

            <Button variant="outline" className="w-full cursor-pointer gap-2" onClick={handleShare}>
              <Share2 size={16} /> {event.can_share ? 'Copy the link' : 'Share'}
            </Button>
            {event.can_share && event.community_slug && (
              <ShareWithCommunities
                kind="event" id={event.event_id} home={{ slug: event.community_slug, name: event.community_name ?? 'its community' }} className="mt-3 w-full"
              />
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}