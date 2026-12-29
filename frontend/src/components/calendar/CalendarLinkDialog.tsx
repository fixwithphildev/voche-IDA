import { CalendarSync, Copy, ExternalLink, Smartphone } from 'lucide-react';
import { toast } from 'sonner';
import { useCalendarLink } from '../../hooks/useHome';
import { homeService } from '../../services/homeService';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from '../ui/dialog';
import { Input } from '../ui/input';
import { Skeleton } from '../ui/skeleton';

/** Puts the whole calendar in someone's own calendar app, where it stays up to date, through a private link. */
export function CalendarLinkDialog() {
  const { data: link, isLoading, error, change } = useCalendarLink();
  const address = link && homeService.calendarAddress(link);
  const forApps = address?.replace(/^https?:/, 'webcal:'); // asks a calendar program to follow it, not to open it once
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(address!);
      toast.success('Link copied');
    } catch {
      toast.error('Could not copy it. Please select the link and copy it yourself.');
    }
  };
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="hero" size="lg" className="cursor-pointer"><CalendarSync /> Add to my own calendar</Button>
      </DialogTrigger>
      <DialogContent
        className="max-h-[90vh] grid-cols-[minmax(0,1fr)] overflow-y-auto sm:max-w-[520px]"
        // Not to the link: it is selected as soon as it has the focus
        onOpenAutoFocus={e => { e.preventDefault(); (e.currentTarget as HTMLElement).focus(); }}
      >
        <DialogHeader className="pr-6">
          <DialogTitle>Add to my own calendar</DialogTitle>
          <DialogDescription>
            See these events on your phone or computer, next to your other plans. New events and changes come by themselves.
          </DialogDescription>
        </DialogHeader>
        {isLoading ? <Skeleton className="h-32" />
          : error ? <p role="alert" className="text-sm">Your link could not be loaded. Please try again later.</p>
            : !link ? (
              <div className="space-y-4">
                <p className="text-sm">
                  For this, you need a private link. Anyone who has it can see the events of your communities, so don't share it. You can stop it at any time.
                </p>
                <Button className="w-full cursor-pointer" disabled={change.isPending} onClick={() => change.mutate(true)}>Make my private link</Button>
              </div>
            ) : (
              <div className="space-y-5">
                <div className="grid gap-2">
                  <Button asChild><a href={forApps}><Smartphone /> iPhone, Mac or Outlook</a></Button>
                  <Button asChild variant="outline">
                    <a href={`https://calendar.google.com/calendar/r?cid=${encodeURIComponent(forApps!)}`} target="_blank" rel="noopener noreferrer">
                      <ExternalLink /> Google Calendar<span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  </Button>
                  <p className="text-sm text-muted-foreground">
                    Google Calendar: do this on a computer. Your phone shows it too after that. Google can take up to a day to show a change.
                  </p>
                </div>
                <div className="space-y-2 border-t border-border pt-4">
                  <label htmlFor="calendar-link" className="text-sm font-medium">Another calendar app</label>
                  <div className="flex flex-wrap gap-2">
                    <Input id="calendar-link" readOnly value={address!} onFocus={e => e.target.select()} className="min-w-[min(200px,100%)] flex-1" />
                    <Button variant="outline" className="cursor-pointer" onClick={copy}><Copy /> Copy</Button>
                  </div>
                  <p className="text-sm text-muted-foreground">Copy the link, and paste it where the app asks for a calendar from the internet, or "from URL".</p>
                </div>
                <div className="space-y-2 border-t border-border pt-4">
                  <p className="text-sm">
                    Anyone who has this link can see the events of your communities, so don't share it. If someone else has it, make a new one: the old link stops working.
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" className="min-h-10 cursor-pointer" disabled={change.isPending} onClick={() => change.mutate(true, { onSuccess: () => toast.success('New link made', { description: 'Add it to your calendar again. The old link no longer works.' }) })}>
                      Make a new link
                    </Button>
                    <Button size="sm" variant="outline" className="min-h-10 cursor-pointer" disabled={change.isPending} onClick={() => change.mutate(false, { onSuccess: () => toast.success('Link stopped', { description: 'It no longer opens your calendar.' }) })}>
                      Stop this link
                    </Button>
                  </div>
                </div>
              </div>
            )}
      </DialogContent>
    </Dialog>
  );
}
