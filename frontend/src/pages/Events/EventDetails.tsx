import { useParams, useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Skeleton } from '../../components/ui/skeleton';
import { Badge } from '../../components/ui/badge';
import {
  Calendar,
  Clock,
  MapPin,
  Users,
  Building,
  ArrowLeft,
  Share2,
  CalendarPlus,
  CheckCircle2,
  Video
} from 'lucide-react';
import { PageHeader } from '../../components/ui/PageHeader';
import { toast } from 'sonner';
import { useAuthContext } from '../../contexts/AuthContext';
import { isEventPassed } from './Events';

import {
  useEventById,
  useRegisterEvent,
  useCancelRegistration
} from '../../hooks/useEvents';
import { usePageTitle } from '../../utils/pageTitle';

export default function EventDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { isAuthenticated, openAuthModal } = useAuthContext();

  const { data: event, isLoading, isError } = useEventById(id);
  usePageTitle(event?.title);
  const registerMutation = useRegisterEvent(id);
  const cancelMutation = useCancelRegistration(id);

  const isRegistered = event?.is_registered;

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

  const handleAddToCalendar = () => {
    if (!isAuthenticated) {
      openAuthModal("Sign in to your Voche account to add events to your calendar.");
      return;
    }
    toast.success('Added to Calendar', {
      description: 'Event has been added to your calendar.'
    });
  };

  const locationText =
    event.location || (event.type === 'webinar' ? 'Online' : 'Global');

  const distanceText = event.timezone ?? 'Online';

  return (
    <div className="container mx-auto p-4 md:p-8 space-y-8 animate-in fade-in duration-500">
      <Button
        variant="ghost"
        onClick={() => navigate('/events')}
        className="mb-4 pl-0 hover:pl-2 transition-all cursor-pointer"
      >
        <ArrowLeft size={16} className="mr-2" /> Back to Events
      </Button>

      <PageHeader
        title={event.title}
        description={event.description}
        badgeText={`${event.type} • ${distanceText}`}
        action={
          <div className="flex gap-3">
            <Button
              variant="hero"
              size="lg"
              className="font-semibold gap-2 cursor-pointer"
              onClick={handleAddToCalendar}
            >
              <CalendarPlus size={20} />
              Add to Calendar
            </Button>

          </div>
        }
      />

      <div className="grid lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-8">
          <Card className="p-8 border-border/60 shadow-sm">
            <h2 className="text-xl font-bold mb-6 flex items-center gap-2">
              <Building className="text-accent" />
              Event Details
            </h2>

            <div className="grid md:grid-cols-2 gap-6 mb-8">
              <div className="space-y-4">
                <div className="flex items-start gap-4 p-4 rounded-xl border border-border bg-muted/50">
                  <Calendar className="text-coral-text mt-0.5 shrink-0" size={22} />
                  <div>
                    <h3 className="font-semibold text-sm text-foreground">Date</h3>
                    <p className="text-foreground text-sm font-semibold mt-0.5">
                      {new Date(event.event_date).toLocaleDateString(undefined, { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-4 p-4 rounded-xl border border-border bg-muted/50">
                  <Clock className="text-muted-foreground mt-0.5 shrink-0" size={22} />
                  <div>
                    <h3 className="font-semibold text-sm text-foreground">Time</h3>
                    <p className="text-foreground text-sm font-semibold mt-0.5">
                      {event.event_time}
                    </p>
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
            <h3 className="font-bold mb-4">Registration Status</h3>

            {isRegistered ? (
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
                Event Passed
              </Button>
            ) : (
              <Button 
                className="w-full mb-4 cursor-pointer font-bold shadow-md py-6 text-base rounded-xl" 
                onClick={handleRegister}
              >
                Register Now
              </Button>
            )}

            <div className="space-y-3">
              <Button variant="outline" className="w-full cursor-pointer gap-2" onClick={handleShare}>
                <Share2 size={16} /> Share
              </Button>

              {event.type === 'webinar' && (
                <Button variant="outline" className="w-full cursor-pointer gap-2">
                  <Video size={16} /> Test Video Access
                </Button>
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}