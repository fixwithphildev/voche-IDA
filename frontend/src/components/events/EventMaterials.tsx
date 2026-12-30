import { useEffect, useRef, useState, type ReactNode } from 'react';
import { FileText, PlayCircle, Plus, type LucideIcon } from 'lucide-react';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { useRemoveRecording, useRemoveSlides } from '../../hooks/useEvents';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { openPrivateFile } from '../../lib/privateLinks';
import { resourceService } from '../../services/resourceService';
import type { Event, EventSlides } from '../../types/db';
import { canHaveMaterials, siteName, whoRunsIt } from '../../utils/events';
import { RecordingModal } from './RecordingModal';
import { SlidesModal } from './SlidesModal';
import { WatchRecording } from './WatchRecording';

/** What stays after an event: its recording and its slides. Those who run the event add them here. */
export function EventMaterials({ event }: { event: Event }) {
  const { recording_link: recording, slides } = event;
  const box = useRef<HTMLDivElement>(null);
  const now = JSON.stringify([recording, slides]);
  const before = useRef(now);
  const removeRecording = useRemoveRecording(event.event_id);
  const removeSlides = useRemoveSlides(event.event_id);

  // The button someone just used is replaced by others: keep the keyboard here, not at the top of the page
  useEffect(() => {
    if (before.current === now) return;
    before.current = now;
    const timer = setTimeout(() => {
      if (document.activeElement === document.body) box.current?.focus({ preventScroll: true });
    }, 300);
    return () => clearTimeout(timer);
  }, [now]);

  const canAdd = event.can_change && canHaveMaterials(event) && !(recording && slides);
  if (!recording && !slides && !canAdd) return null;
  return (
    <div ref={box} tabIndex={-1} className="space-y-4 outline-none">
      {recording && (
        <MaterialCard
          event={event} icon={PlayCircle} title="Recording" text={`The video opens on ${siteName(recording)}, in a new tab.`}
          open={<WatchRecording link={recording} size="lg" className="gap-2 font-semibold shrink-0" />}
          change={<RecordingModal event={event}><Button size="sm" variant="outline" className="cursor-pointer">Change link</Button></RecordingModal>}
          removing={removeRecording.isPending} onRemove={() => removeRecording.mutate()}
        />
      )}
      {slides && (
        <MaterialCard
          event={event} icon={FileText} title="Slides"
          text={slides.url ? `They open on ${siteName(slides.url)}, in a new tab.` : 'A PDF. It opens in a new tab.'}
          open={<OpenSlides slides={slides} />}
          change={<SlidesModal event={event}><Button size="sm" variant="outline" className="cursor-pointer">Replace</Button></SlidesModal>}
          removing={removeSlides.isPending} onRemove={() => removeSlides.mutate()}
        />
      )}
      {canAdd && (
        <Card className="p-6 border-dashed shadow-none flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="font-bold">{recording ? 'Are there slides?' : slides ? 'Is there a recording?' : 'Is there a recording, or slides?'}</h2>
            <p className="text-sm text-muted-foreground">
              {event.community_name ? `The people in ${event.community_name}` : 'Everyone'} can open what you add, here and in Resources. Only {whoRunsIt(event)} can see this box.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 shrink-0">
            {!recording && <RecordingModal event={event}><Button className="gap-2 cursor-pointer"><Plus size={16} /> Add recording</Button></RecordingModal>}
            {!slides && <SlidesModal event={event}><Button className="gap-2 cursor-pointer"><Plus size={16} /> Add slides</Button></SlidesModal>}
          </div>
        </Card>
      )}
    </div>
  );
}

function MaterialCard({ event, icon: Icon, title, text, open, change, removing, onRemove }: {
  event: Event; icon: LucideIcon; title: string; text: string; open: ReactNode; change: ReactNode; removing: boolean; onRemove: () => void;
}) {
  const [sure, setSure] = useState(false);
  return (
    <Card className="p-6 border-border/60 shadow-sm space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="min-w-0">
          <h2 className="text-xl font-bold flex items-center gap-2"><Icon className="text-accent" /> {title}</h2>
          <p className="text-sm text-muted-foreground mt-1">{text}</p>
        </div>
        {open}
      </div>
      {event.can_change && (
        <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
          <span className="text-sm text-muted-foreground mr-auto">For {whoRunsIt(event)}</span>
          {sure ? (
            <>
              <Button size="sm" variant="destructive" className="cursor-pointer" disabled={removing} onClick={onRemove}>Yes, remove it</Button>
              <Button size="sm" variant="outline" className="cursor-pointer" onClick={() => setSure(false)}>Keep it</Button>
            </>
          ) : (
            <>
              {change}
              <Button size="sm" variant="ghost" className="cursor-pointer" aria-label={`Remove: ${title}`} onClick={() => setSure(true)}>Remove</Button>
            </>
          )}
        </div>
      )}
    </Card>
  );
}

function OpenSlides({ slides }: { slides: EventSlides }) {
  const { handleError } = useErrorHandler();
  const look = <><FileText size={18} /> Open the slides<span className="sr-only"> (in a new tab)</span></>;
  if (slides.url) {
    return <Button asChild size="lg" className="gap-2 font-semibold shrink-0"><a href={slides.url} target="_blank" rel="noopener noreferrer">{look}</a></Button>;
  }
  const openFile = async () => {
    try {
      await openPrivateFile(() => resourceService.getFileLink(slides.resource_id));
    } catch (err) {
      handleError(err, 'Could not open the slides. Please try again.');
    }
  };
  return <Button size="lg" className="gap-2 font-semibold shrink-0 cursor-pointer" onClick={openFile}>{look}</Button>;
}
