import { Link, useNavigate } from 'react-router-dom';
import { Clock, Flag, Heart, MoreHorizontal, Pin, PinOff, Reply } from 'lucide-react';
import { Avatar, AvatarFallback } from '../ui/avatar';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { CardLink } from '../ui/CardLink';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '../ui/dropdownmenu';
import { useAuthContext } from '../../contexts/AuthContext';
import { useLikePost, useUnlikePost } from '../../hooks/useCommunity';
import type { ForumPost } from '../../types/db';
import type { Space } from '../../services/communitySpaceService';
import { ModerationStatusBadge, VerifiedHcpBadge } from './ModerationBadges';
import { SharedFrom } from './SharedFrom';

/** A post in a list. */
export function PostCard({ post, space, showSpace, onReport, onPin }: {
  post: ForumPost;
  /** The community whose list this is. The post can be from another one, which shared it */
  space?: Space;
  /** Say which community it is from, in a list from several */
  showSpace?: boolean;
  /** Left out once it is reported */
  onReport?: () => void;
  /** Only for the moderators of its community */
  onPin?: () => void;
}) {
  const navigate = useNavigate();
  const { user, isAuthenticated, openAuthModal } = useAuthContext();
  const like = useLikePost(post.community_id);
  const unlike = useUnlikePost(post.community_id);
  const isAuthor = post.user_id === user?.id;
  const address = `/community/${post.community_id}/posts/${post.post_id}`;
  const isShared = !!space && post.community_slug !== space.slug;
  const back = isShared ? { path: `/community/${space.slug}`, name: space.name } : undefined;

  // The new number shows at once, and the server's own number after it
  const changing = like.isPending || unlike.isPending;
  const isLiked = changing ? like.isPending : !!post.is_liked_by_me;
  const likes = post.likes_count + (like.isPending ? 1 : unlike.isPending ? -1 : 0);

  const handleLike = () => {
    if (!isAuthenticated) openAuthModal('Sign in to your Voche account to react to community posts.');
    else if (!changing) (post.is_liked_by_me ? unlike : like).mutate(post.post_id);
  };
  const canReport = !isAuthor && !!onReport;

  return (
    <Card
      className="group relative cursor-pointer border-transparent p-6 transition-all duration-300 hover:border-primary/10 hover:shadow-lg"
      onClick={() => navigate(address, { state: back && { back } })}
    >
      <div className="flex gap-4">
        <Avatar className="h-12 w-12 bg-primary-color shadow-sm">
          <AvatarFallback className="bg-primary-muted font-bold text-primary">
            {(post.author_name ?? 'AN').split(' ').map(n => n[0]).join('')}
          </AvatarFallback>
        </Avatar>

        <div className="min-w-0 flex-1 space-y-3">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0 space-y-1">
              {(post.is_pinned || isShared || (showSpace && post.community_slug)) && (
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-semibold">
                  {post.is_pinned && <span className="flex items-center gap-1 text-muted-foreground"><Pin size={12} aria-hidden="true" />Pinned</span>}
                  {showSpace && post.community_slug && (
                    <Link to={`/community/${post.community_slug}`} onClick={e => e.stopPropagation()} className="text-primary-color hover:underline">{post.community_name}</Link>
                  )}
                  {isShared && <SharedFrom item={post} />}
                </div>
              )}
              <h2 className="break-words text-lg font-bold text-foreground transition-colors group-hover:text-primary">
                <CardLink to={address} back={back}>{post.title}</CardLink>
              </h2>
              <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                <span className="flex flex-wrap items-center gap-1.5 font-medium text-foreground">
                  {post.author_name ?? 'Anonymous'}
                  <VerifiedHcpBadge show={post.author_is_verified_hcp} />
                  {isAuthor && (
                    <Badge variant="secondary" className="border-primary-color/30 bg-primary-color/10 px-2 py-0 text-[10px] font-semibold text-primary-color">Author</Badge>
                  )}
                  <ModerationStatusBadge status={post.moderation_status} />
                </span>
                <span aria-hidden="true">•</span>
                <Clock size={12} aria-hidden="true" />
                <span>{new Date(post.created_at).toLocaleDateString()}</span>
                <Badge variant="secondary" className="bg-muted text-muted-foreground">{post.post_type}</Badge>
              </div>
            </div>

            {(canReport || onPin) && (
              // The menu renders in a portal, but React still bubbles its clicks to the card
              <div onClick={e => e.stopPropagation()}>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0 cursor-pointer text-muted-foreground" aria-label={`More options for ${post.title}`}>
                      <MoreHorizontal size={18} />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end" className="rounded-xl border border-border bg-background p-1 text-foreground shadow-lg">
                    {onPin && (
                      <DropdownMenuItem className="cursor-pointer gap-2" onSelect={onPin}>
                        {post.is_pinned ? <><PinOff size={14} />Unpin</> : <><Pin size={14} />Pin to the top</>}
                      </DropdownMenuItem>
                    )}
                    {canReport && <DropdownMenuItem className="cursor-pointer gap-2" onSelect={onReport}><Flag size={14} />Report post</DropdownMenuItem>}
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            )}
          </div>

          <p className="line-clamp-2 break-words leading-relaxed text-muted-foreground">{post.content}</p>

          {!!post.tags?.length && (
            <div className="flex flex-wrap gap-2">
              {post.tags.map(tag => <Badge key={tag} variant="outline" className="border-muted bg-muted/20 text-xs">#{tag}</Badge>)}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-dashed border-border pt-3">
            <div className="flex items-center gap-4 text-sm font-medium">
              <button
                type="button"
                className={`flex cursor-pointer items-center gap-1.5 transition-colors hover:text-destructive ${isLiked ? 'text-destructive' : 'text-muted-foreground'}`}
                onClick={e => { e.stopPropagation(); handleLike(); }}
                aria-pressed={isLiked}
                aria-label={`Like, ${likes} so far`}
              >
                <Heart size={16} className={isLiked ? 'fill-current' : ''} />
                {likes}
              </button>
              <div className="flex items-center gap-1.5 text-muted-foreground"><Reply size={16} aria-hidden="true" />{post.replies_count} {post.replies_count === 1 ? 'Reply' : 'Replies'}</div>
            </div>
            <span aria-hidden="true" className="text-sm font-medium text-primary-color">View discussion</span>
          </div>
        </div>
      </div>
    </Card>
  );
}
