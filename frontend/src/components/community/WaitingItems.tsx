import { Link } from 'react-router-dom';
import { Calendar, FileText, Link2 } from 'lucide-react';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Skeleton } from '../ui/skeleton';
import { useDecideItem, useWaitingItems, type ItemKind } from '../../hooks/useCommunityItems';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { openPrivateFile } from '../../lib/privateLinks';
import type { Space } from '../../services/communitySpaceService';
import { resourceService } from '../../services/resourceService';
import type { Event, Resource } from '../../types/db';
import { eventDay, eventTime } from '../../utils/events';
import { languageName } from '../../utils/languages';
import { EventExtras } from '../events/EventExtras';
import { PublishOrNot } from './PublishOrNot';

/** Events and resources that members sent in, for the moderators. */
export function WaitingItems({ space }: { space: Space }) {
  const { events, resources, isLoading, isError } = useWaitingItems(space);
  if (isLoading) return <Skeleton className="h-20 w-full" />;
  if (isError) return <p role="alert" className="text-sm">They could not be loaded. Please try again later.</p>;
  if (events.length + resources.length === 0) return <p className="text-sm text-muted-foreground">Nothing is waiting.</p>;
  return (
    <ul className="space-y-4">
      {events.map(event => (
        <Item key={event.event_id} kind="event" id={event.event_id} item={event} from={event.suggester_name}><EventFacts event={event} /></Item>
      ))}
      {resources.map(resource => (
        <Item key={resource.resource_id} kind="resource" id={resource.resource_id} item={resource} from={resource.submitter_name}><ResourceFacts resource={resource} /></Item>
      ))}
    </ul>
  );
}

function Item({ kind, id, item, from, children }: {
  kind: ItemKind; id: string; item: Event | Resource; from?: string | null; children: React.ReactNode;
}) {
  const decide = useDecideItem(kind, id);
  return (
    <li className="space-y-3 rounded-lg border border-border p-4">
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="secondary">{kind === 'event' ? 'Event' : 'Resource'}</Badge>
          <Badge variant="outline" className="font-normal capitalize text-muted-foreground">{item.type}</Badge>
        </div>
        <h3 className="break-words font-semibold"><Link to={`/${kind}s/${id}`} className="hover:underline">{item.title}</Link></h3>
        <p className="text-xs text-muted-foreground">{from || 'A member'} · {new Date(item.created_at).toLocaleDateString()}</p>
      </div>
      {children}
      <p className="max-h-60 overflow-y-auto whitespace-pre-wrap break-words text-sm" tabIndex={0}>{item.description}</p>
      <PublishOrNot id={id} title={item.title} reasonNeeded pending={decide.isPending} onDecide={(publish, reason) => decide.mutate({ publish, reason })} />
    </li>
  );
}

function EventFacts({ event }: { event: Event }) {
  return (
    <div className="space-y-1 text-sm">
      <p className="flex items-center gap-1.5"><Calendar size={14} className="shrink-0" aria-hidden="true" />{eventDay(event).toLocaleDateString()}, {eventTime(event)}</p>
      <p className="break-all">
        {event.virtual_link
          ? <a href={event.virtual_link} target="_blank" rel="noopener noreferrer" className="text-primary-color underline">{event.virtual_link}<span className="sr-only"> (opens in a new tab)</span></a>
          : event.location}
      </p>
      <EventExtras event={event} />
    </div>
  );
}

function ResourceFacts({ resource }: { resource: Resource }) {
  const { handleError } = useErrorHandler();
  const openFile = async () => {
    try {
      await openPrivateFile(() => resourceService.getFileLink(resource.resource_id));
    } catch (err) {
      handleError(err, 'Could not open the file.');
    }
  };
  return (
    <div className="space-y-2">
      <p className="text-sm">{[resource.category, resource.disease_area, languageName(resource.language), resource.version_note].filter(Boolean).join(' · ')}</p>
      <div className="flex flex-wrap gap-2">
      {resource.has_file && <Button size="sm" variant="outline" className="cursor-pointer gap-1.5" onClick={openFile}><FileText size={14} />Open the file</Button>}
      {resource.url && (
        <Button size="sm" variant="outline" className="gap-1.5" asChild>
          <a href={resource.url} target="_blank" rel="noopener noreferrer"><Link2 size={14} />Open the link<span className="sr-only"> (opens in a new tab)</span></a>
        </Button>
      )}
      </div>
    </div>
  );
}
