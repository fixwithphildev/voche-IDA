import { CalendarPlus, ExternalLink, Smartphone } from 'lucide-react';
import { Button } from '../ui/button';
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuTrigger,
} from '../ui/dropdownmenu';
import { eventService } from '../../services/eventService';
import { googleCalendarLink, startForMe } from '../../utils/events';
import type { Event } from '../../types/db';

/** Puts a copy of the event in someone's own calendar, at the hour where they are. */
export function AddToCalendar({ event }: { event: Event }) {
  if (!event.starts_at) return null;
  const itemClass = 'cursor-pointer gap-3 py-3';
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="hero" size="lg" className="font-semibold gap-2 cursor-pointer">
          <CalendarPlus size={20} />
          Add to Calendar
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" collisionPadding={16} className="w-72 max-w-[calc(100vw-2rem)]">
        <DropdownMenuLabel>
          {startForMe(event.starts_at)}
          <span className="block text-xs font-normal text-muted-foreground">The time where you are</span>
        </DropdownMenuLabel>
        <DropdownMenuItem asChild className={itemClass}>
          <a href={googleCalendarLink(event, event.starts_at)} target="_blank" rel="noopener noreferrer">
            <ExternalLink size={16} className="shrink-0" /> Google Calendar
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        </DropdownMenuItem>
        <DropdownMenuItem asChild className={itemClass}>
          <a href={eventService.calendarFile(event.event_id)}>
            <Smartphone size={16} className="shrink-0" /> iPhone, Outlook and others
          </a>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
