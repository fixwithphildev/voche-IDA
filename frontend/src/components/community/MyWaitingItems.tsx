import { Link } from 'react-router-dom';
import { Badge } from '../ui/badge';
import { Card } from '../ui/card';
import { useMyWaitingItems, type ItemKind } from '../../hooks/useCommunityItems';
import type { Space } from '../../services/communitySpaceService';

/** Only for whoever sent them in: what a moderator still has to read, or did not publish. */
export function MyWaitingItems({ space, kind }: { space: Space; kind: ItemKind }) {
  const items = useMyWaitingItems(space, kind);
  if (items.length === 0) return null;
  return (
    <Card className="space-y-3 border-dashed p-5 shadow-none">
      <div>
        <h2 className="font-semibold">You sent these in</h2>
        <p className="text-sm text-muted-foreground">Only you and those who approve them can see them.</p>
      </div>
      <ul className="divide-y divide-border">
        {items.map(item => (
          <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
            <div className="min-w-0">
              <Link to={`/${kind}s/${item.id}`} className="break-words font-medium hover:text-primary-color hover:underline">{item.title}</Link>
              {item.rejection_reason && <p className="break-words text-sm text-muted-foreground">Reason: {item.rejection_reason}</p>}
            </div>
            <Badge variant={item.approval_status === 'rejected' ? 'destructive' : 'secondary'}>
              {item.approval_status === 'rejected' ? 'Not published' : item.approval_status !== 'archived' ? 'Waiting for approval'
                : 'withdrawn' in item && item.withdrawn ? 'You took it out' : 'Taken out'}
            </Badge>
          </li>
        ))}
      </ul>
    </Card>
  );
}
