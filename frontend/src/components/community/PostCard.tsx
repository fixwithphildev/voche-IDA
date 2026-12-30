import { Link, useNavigate } from 'react-router-dom';
import { Clock, Flag, MoreHorizontal, Paperclip, Pin, PinOff, Reply } from 'lucide-react';
import { Avatar, AvatarFallback } from '../ui/avatar';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { CardLink } from '../ui/CardLink';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '../ui/dropdownmenu';
import { useAuthContext } from '../../contexts/AuthContext';
import type { ForumPost } from '../../types/db';
import type { Space } from '../../services/communitySpaceService';
import { ModerationStatusBadge, VerifiedHcpBadge, isPublished } from './ModerationBadges';
import { ReactionButton } from './ReactionButton';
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
  const { user } = useAuthContext();
  const isAuthor = post.user_id === user?.id;
  const address = `/community/${post.community_id}/posts/${post.post_id}`;
  const isShared = !!space && post.community_slug !== space.slug;
  const back = isShared ? { path: `/community/${space.slug}`, name: space.name } : undefined;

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
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm font-medium">
              <ReactionButton item={post} communityId={post.community_id} postId={post.post_id} disabled={!isPublished(post.moderation_status)} />
              <div className="flex items-center gap-1.5 text-muted-foreground"><Reply size={16} aria-hidden="true" />{post.replies_count} {post.replies_count === 1 ? 'Reply' : 'Replies'}</div>
              {!!post.files_count && (
                <div className="flex items-center gap-1.5 text-muted-foreground"><Paperclip size={16} aria-hidden="true" />{post.files_count} {post.files_count === 1 ? 'File' : 'Files'}</div>
              )}
            </div>
            <span aria-hidden="true" className="text-sm font-medium text-primary-color">View discussion</span>
          </div>
        </div>
      </div>
    </Card>
  );
}
