import { useState, type ReactNode } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from '../ui/dialog';
import { Skeleton } from '../ui/skeleton';
import { useWhoRegistered } from '../../hooks/useEvents';
import type { Event } from '../../types/db';
import { whoRunsIt } from '../../utils/events';

/** For those who run the event: the names of the people who are coming. */
export function WhoRegisteredModal({ event, children }: { event: Event; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const { data: people = [], isLoading, isError } = useWhoRegistered(event.event_id, open);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>{children}</DialogTrigger>
      <DialogContent className="sm:max-w-[440px]">
        <DialogHeader>
          <DialogTitle>Who registered</DialogTitle>
          <DialogDescription>
            Only {whoRunsIt(event)} can see these names. Please don't pass them on.
          </DialogDescription>
        </DialogHeader>
        {isLoading ? <Skeleton className="h-24 w-full" /> : isError ? (
          <p role="alert" className="text-sm">The names could not be loaded. Please try again later.</p>
        ) : people.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nobody has registered yet.</p>
        ) : (
          <>
            <p className="text-sm font-medium">
              {people.length} {people.length === 1 ? 'person' : 'people'}{event.max_participants ? `, ${event.max_participants} places` : ''}
            </p>
            <ul className="max-h-[50vh] divide-y divide-border overflow-y-auto rounded-lg border border-border" tabIndex={0} aria-label="People who registered">
              {people.map(person => <li key={person.user_id} className="break-words px-4 py-2 text-sm">{person.name}</li>)}
            </ul>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
