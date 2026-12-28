import { Forward } from 'lucide-react';

/** In a list: this belongs to another community, which shared it. here: the community of the list, if it is of one. */
export function SharedFrom({ item, here, className = '' }: {
  item: { community_slug?: string | null; community_name?: string | null }; here?: string; className?: string;
}) {
  if (!item.community_slug || item.community_slug === here) return null;
  return (
    <span className={`inline-flex min-w-0 items-center gap-1 text-xs font-medium text-muted-foreground ${className}`}>
      <Forward size={14} className="shrink-0" aria-hidden="true" /><span className="min-w-0 break-words">Shared by {item.community_name}</span>
    </span>
  );
}
