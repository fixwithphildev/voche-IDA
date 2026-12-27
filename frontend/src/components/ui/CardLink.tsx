import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

/**
 * The title of a card that opens a page. The whole card can be clicked with a mouse;
 * this is the link in it for the keyboard and for screen readers.
 */
export function CardLink({ to, children }: { to: string; children: ReactNode }) {
  // Without stopPropagation the card would open the same page a second time
  return <Link to={to} onClick={e => e.stopPropagation()} className="rounded-sm">{children}</Link>;
}
