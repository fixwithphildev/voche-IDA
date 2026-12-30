import { Link } from 'react-router-dom';
import { Archive } from 'lucide-react';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { usePutBack, useTakenOut } from '../../hooks/useResourceActions';

/** For those who can put them back: what a moderator took out. communityId: none for what is for all of VOCHE. */
export function TakenOutResources({ communityId, canSee }: { communityId?: string; canSee: boolean }) {
  const { data: resources = [] } = useTakenOut(communityId, canSee);
  const putBack = usePutBack();
  if (!canSee || resources.length === 0) return null;
  return (
    <Card className="border-dashed p-5 shadow-none">
      <details>
        <summary className="cursor-pointer font-semibold"><Archive size={16} className="mr-2 inline" aria-hidden="true" />Taken out ({resources.length})</summary>
        <ul className="mt-3 divide-y divide-border">
          {resources.map(resource => (
            <li key={resource.resource_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0 flex-1">
                <Link to={`/resources/${resource.resource_id}`} className="break-words font-medium hover:text-primary-color hover:underline">{resource.title}</Link>
                {resource.rejection_reason && <p className="break-words text-sm text-muted-foreground">Reason: {resource.rejection_reason}</p>}
              </div>
              <Button
                size="sm" variant="outline" className="cursor-pointer" disabled={putBack.isPending}
                aria-label={`Put back ${resource.title}`} onClick={() => putBack.mutate(resource.resource_id)}
              >
                Put back
              </Button>
            </li>
          ))}
        </ul>
      </details>
    </Card>
  );
}
