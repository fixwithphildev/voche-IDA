import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight, BookOpen, Calendar, FileText, FlaskConical, Handshake, MessageSquareQuote, Shapes,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { Card } from '../ui/card';
import { TrustBadge } from './TrustBadge';
import type { BlockKind, TrustLabel } from '../../types/blocks';

const KINDS: Record<BlockKind, { name: string; action: string; icon: LucideIcon }> = {
  topic: { name: 'Topic', action: 'View topic', icon: Shapes },
  trial: { name: 'Trial', action: 'View trial', icon: FlaskConical },
  guide: { name: 'Guide', action: 'Read guide', icon: BookOpen },
  review: { name: 'Experience review', action: 'Read review', icon: MessageSquareQuote },
  request: { name: 'Request', action: 'View request', icon: Handshake },
  event: { name: 'Event', action: 'View event', icon: Calendar },
  resource: { name: 'Resource', action: 'View resource', icon: FileText },
};

export interface BlockCardProps {
  kind: BlockKind;
  title: string;
  summary?: string | null;
  href: string;
  trustLabel?: TrustLabel | null;
  /** Only the first 2 are shown. */
  tags?: string[];
  actionLabel?: string;
  /** A control beside the trust label, such as Save. */
  corner?: ReactNode;
}

/** One card for every kind of block: in topic hubs, directories, search results and related lists. */
export function BlockCard({ kind, title, summary, href, trustLabel, tags = [], actionLabel, corner }: BlockCardProps) {
  const { name, action, icon: Icon } = KINDS[kind];
  return (
    <Card className="group relative flex h-full flex-col gap-3 p-5 border border-[hsl(var(--border))] bg-[hsl(var(--card))] transition-shadow duration-300 hover:shadow-xl focus-within:ring-2 focus-within:ring-[hsl(var(--ring))]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          <Icon size={14} aria-hidden="true" /> {name}
        </span>
        {/* Above the card-wide link, so the badge's hint can be read */}
        {(trustLabel || corner) && (
          <span className="relative z-10 inline-flex items-center gap-1">
            <TrustBadge label={trustLabel} />
            {corner}
          </span>
        )}
      </div>
      <h3 className="font-bold text-lg leading-snug line-clamp-2">{title}</h3>
      {summary && <p className="text-sm text-muted-foreground line-clamp-3">{summary}</p>}
      {tags.length > 0 && (
        <ul className="flex flex-wrap gap-2 text-xs font-medium text-muted-foreground">
          {tags.slice(0, 2).map(tag => (
            <li key={tag} className="rounded bg-[hsl(var(--muted))] px-2 py-1">{tag}</li>
          ))}
        </ul>
      )}
      {/* The one action: its hit area covers the whole card */}
      <Link
        to={href}
        aria-label={`${actionLabel ?? action}: ${title}`}
        className="mt-auto inline-flex items-center gap-1 self-start pt-1 text-sm font-semibold text-primary-color after:absolute after:inset-0 focus-visible:outline-none"
      >
        {actionLabel ?? action} <ArrowRight size={14} aria-hidden="true" />
      </Link>
    </Card>
  );
}
