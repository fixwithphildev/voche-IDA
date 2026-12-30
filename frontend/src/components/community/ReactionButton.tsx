import { Heart } from 'lucide-react';
import { useAuthContext } from '../../contexts/AuthContext';
import { useReact } from '../../hooks/useCommunity';
import { cn } from '../../lib/utils';
import type { Reaction, Reactions } from '../../types/db';
import { Button } from '../ui/button';
import { DropdownMenu, DropdownMenuContent, DropdownMenuRadioGroup, DropdownMenuRadioItem, DropdownMenuTrigger } from '../ui/dropdownmenu';
import { REACTIONS } from './reactions';

/** How people reacted to a post or a reply, and a menu to do it too. Choosing the same one again takes it back. */
export function ReactionButton({ item, communityId, postId, replyId, disabled }: {
  item: Reactions;
  communityId: string;
  /** One of these two */
  postId?: string;
  replyId?: string;
  /** It isn't published */
  disabled?: boolean;
}) {
  const { isAuthenticated, openAuthModal } = useAuthContext();
  const react = useReact(communityId);

  // What they choose shows at once, and the server's own numbers after it
  const saved = item.my_reaction ?? null;
  const mine = react.isPending ? react.variables.reaction : saved;
  const change = (id: Reaction) => (id === mine ? 1 : 0) - (id === saved ? 1 : 0);
  const count = (id: Reaction) => (item.reactions?.[id] ?? 0) + change(id);
  const total = Math.max(0, item.likes_count + (mine ? 1 : 0) - (saved ? 1 : 0));
  const used = REACTIONS.filter(({ id }) => count(id) > 0);
  const chosen = REACTIONS.find(({ id }) => id === mine);
  const Icon = chosen?.Icon ?? Heart;
  const summary = used.map(({ id, name }) => `${count(id)} ${name}`).join(', ');

  const choose = (reaction: Reaction) => {
    if (!react.isPending) react.mutate({ postId, replyId, reaction: reaction === mine ? null : reaction });
  };

  const button = (
    <Button
      type="button" variant="ghost" size="sm" disabled={disabled}
      className={cn('h-8 cursor-pointer gap-1.5 px-2 text-sm', chosen ? 'bg-primary-color/10 text-primary-color hover:bg-primary-color/20 hover:text-primary-color' : 'text-muted-foreground')}
      aria-label={chosen ? `Your reaction: ${chosen.name}. Change it` : `React to this ${postId ? 'post' : 'reply'}`}
      onClick={isAuthenticated ? undefined : () => openAuthModal('Sign in to your Voche account to react to what people write.')}
    >
      <Icon size={16} aria-hidden="true" />
      {chosen?.name ?? 'React'}
    </Button>
  );

  return (
    // The menu renders in a portal, but React still bubbles its clicks to the card around it
    <div className="flex items-center gap-1.5" onClick={e => e.stopPropagation()}>
      {isAuthenticated && !disabled ? (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>{button}</DropdownMenuTrigger>
          <DropdownMenuContent align="start" className="rounded-xl border border-border bg-background p-1 text-foreground shadow-lg">
            <DropdownMenuRadioGroup value={mine ?? ''} onValueChange={value => choose(value as Reaction)}>
              {REACTIONS.map(({ id, name, Icon: Choice }) => (
                <DropdownMenuRadioItem key={id} value={id} className="cursor-pointer gap-2">
                  <Choice size={16} aria-hidden="true" />
                  <span className="flex-1">{name}</span>
                  {count(id) > 0 && <span className="pl-4 text-xs">{count(id)}</span>}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      ) : button}
      {total > 0 && (
        <span className="flex items-center gap-1 text-sm text-muted-foreground" title={summary}>
          {used.map(({ id, Icon: Used }) => <Used key={id} size={14} aria-hidden="true" />)}
          <span aria-hidden="true">{total}</span>
          <span className="sr-only">{total === 1 ? '1 reaction' : `${total} reactions`}{summary && `: ${summary}`}</span>
        </span>
      )}
    </div>
  );
}
