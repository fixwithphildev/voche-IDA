import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Archive, Calendar, Pencil, Undo2 } from 'lucide-react';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { usePutBack } from '../../hooks/useResourceActions';
import type { Resource } from '../../types/db';
import { SubmitResourceModal } from './SubmitResourceModal';
import { TakeOutModal } from './TakeOutModal';

/** For whoever shared it and those who approve resources: correct it, take it out, put it back. */
export function ResourceActions({ resource }: { resource: Resource }) {
  const [changing, setChanging] = useState(false);
  const putBack = usePutBack();
  const taken_out = resource.approval_status === 'archived';
  if (!resource.can_change && !resource.can_take_out && !resource.can_put_back) return null;
  return (
    <Card className="flex flex-wrap items-center gap-2 border-dashed p-4 shadow-none">
      <span className="mr-auto pl-2 text-sm text-muted-foreground">
        {resource.is_mine ? 'You shared this' : `For ${resource.community_slug ? 'the moderators and the VOCHE Team' : 'the VOCHE Team'}`}
      </span>
      {resource.can_put_back && (
        <Button size="sm" className="cursor-pointer gap-2" disabled={putBack.isPending} onClick={() => putBack.mutate(resource.resource_id)}>
          <Undo2 size={14} /> Put back
        </Button>
      )}
      {resource.can_change && (
        <Button size="sm" variant="outline" className="cursor-pointer gap-2" onClick={() => setChanging(true)}>
          <Pencil size={14} /> {taken_out && !resource.changes_at_once ? 'Send in again' : 'Change'}
        </Button>
      )}
      {resource.can_take_out && (
        <TakeOutModal resource={resource}>
          <Button size="sm" variant="ghost" className="cursor-pointer gap-2"><Archive size={14} /> Take out</Button>
        </TakeOutModal>
      )}
      {changing && <SubmitResourceModal open onOpenChange={setChanging} resource={resource} />}
    </Card>
  );
}

/** Recordings and slides are changed on the page of their event. */
export function FromEvent({ resource }: { resource: Resource }) {
  if (!resource.event_id) return null;
  return (
    <p className="mt-4 flex items-center gap-2 text-sm text-muted-foreground">
      <Calendar size={16} className="shrink-0" aria-hidden="true" />
      <span>{resource.event_part === 'recording' ? 'The recording' : 'The slides'} of <Link to={`/events/${resource.event_id}`} className="text-primary-color underline">this event</Link></span>
    </p>
  );
}
