import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Label } from '../ui/label';
import { Skeleton } from '../ui/skeleton';
import { Textarea } from '../ui/textarea';
import { useDecideReport, useReportedPosts } from '../../hooks/useCommunitySpaces';
import type { ReportedPost, Space } from '../../services/communitySpaceService';
import { messagingService } from '../../services/messagingService';
import { PrivateFile } from '../files/PrivateFile';
import { PostFiles } from './PostFiles';
import { reasonLabel } from './ReportModal';
import { count } from '../../utils/count';
import { ROLES } from './spaceInfo';
import { MeasureSelect, measureHint, type Measure } from './WarnOrMute';

const idOf = (item: ReportedPost) => (item.message_id ?? item.comment_id ?? item.post_id)!;

/** What members reported here, for the moderators. */
export function ReportedPosts({ space }: { space: Space }) {
  const { data = [], isLoading, error } = useReportedPosts(space.slug);
  if (isLoading) return <Skeleton className="h-20 w-full" />;
  if (error) return <p role="alert" className="text-sm">The reports could not be loaded. Please try again later.</p>;
  if (data.length === 0) return <p className="text-sm text-muted-foreground">Nothing is reported.</p>;
  return <ul className="space-y-4">{data.map(item => <ReportedItem key={idOf(item)} slug={space.slug} item={item} />)}</ul>;
}

function ReportedItem({ slug, item }: { slug: string; item: ReportedPost }) {
  const decide = useDecideReport(slug);
  const [removing, setRemoving] = useState(false);
  const [measure, setMeasure] = useState<Measure>('');
  const [reason, setReason] = useState('');
  const id = idOf(item);
  const name = item.message_id ? 'the message in the chat' : item.comment_id ? `the reply in ${item.title}` : item.title;
  const author = item.author_name ?? 'Anonymous';

  const remove = () => decide.mutate({
    itemId: id, remove: true, reason: reason.trim(),
    ...(measure === 'warn' ? { person: 'warn' as const } : measure ? { person: 'mute' as const, days: measure } : {}),
  });

  return (
    <li className="space-y-3 rounded-lg border border-border p-4">
      <div className="space-y-1">
        <h3 className="break-words font-semibold">
          {item.post_id ? (
            <Link to={`/community/${item.community_id}/posts/${item.post_id}${item.comment_id ? `#reply-${item.comment_id}` : ''}`} className="hover:underline">{item.comment_id ? `Reply in "${item.title}"` : item.title}</Link>
          ) : 'Message in the chat'}
        </h3>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          {author}{item.author_role ? ` (${ROLES[item.author_role].label})` : item.author_name && ' (no longer in this community)'} · {new Date(item.created_at).toLocaleDateString()}
          {item.warnings > 0 && <Badge variant="secondary">Warned {count(item.warnings, 'time')} here</Badge>}
          {item.is_out_of_sight && <Badge variant="secondary">Others can't see it until someone decides</Badge>}
        </div>
      </div>
      {item.content && <p className="max-h-60 overflow-y-auto whitespace-pre-wrap break-words text-sm" tabIndex={0}>{item.content}</p>}
      {item.post_id ? <PostFiles files={item.files} communityId={item.community_id} postId={item.post_id} /> : <MessageFiles item={item} />}
      <div className="space-y-1 rounded-lg bg-muted/40 p-3 text-sm">
        <p><strong>{count(item.reports, 'report')}:</strong> {item.reasons.map(reasonLabel).join(', ')}</p>
        {item.notes.length > 0 && <ul className="space-y-1">{item.notes.map((note, index) => <li key={index} className="whitespace-pre-wrap break-words text-muted-foreground">"{note}"</li>)}</ul>}
      </div>
      {!removing ? (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" className="cursor-pointer" disabled={decide.isPending} onClick={() => decide.mutate({ itemId: id, remove: false })} aria-label={`Keep ${name}`}>Keep it</Button>
          <Button size="sm" variant="outline" className="cursor-pointer" disabled={decide.isPending} onClick={() => setRemoving(true)} aria-label={`Remove ${name}`}>Remove it</Button>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor={`why-${id}`}>Why do you remove it? {author} reads this.</Label>
            <Textarea id={`why-${id}`} value={reason} onChange={e => setReason(e.target.value)} maxLength={500} className="min-h-[70px]" autoFocus />
          </div>
          {item.can_warn && (
            <div className="space-y-2">
              <Label htmlFor={`person-${id}`}>What about {author}?</Label>
              <MeasureSelect id={`person-${id}`} value={measure} onChange={setMeasure} nothing="Nothing more" canMute={item.can_mute} />
              <p id={`person-${id}-hint`} className="text-sm text-muted-foreground" aria-live="polite">{measureHint(measure)}</p>
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="destructive" className="cursor-pointer" disabled={decide.isPending || reason.trim().length < 3} onClick={remove}>Remove it</Button>
            <Button size="sm" variant="outline" className="cursor-pointer" disabled={decide.isPending} onClick={() => setRemoving(false)}>Back</Button>
          </div>
        </div>
      )}
    </li>
  );
}

/** Only people in the chat can open its files. Another moderator sees their names. */
function MessageFiles({ item }: { item: ReportedPost }) {
  const { chat_id: chatId, files } = item;
  if (files.length === 0) return null;
  if (!chatId) return <p className="break-words text-sm text-muted-foreground">With {count(files.length, 'file')}: {files.map(file => file.file_name).join(', ')}. Only people in the chat can open {files.length === 1 ? 'it' : 'them'}.</p>;
  return (
    <ul className="flex flex-wrap gap-2" aria-label="Files">
      {files.map(file => <li key={file.id} className="max-w-full"><PrivateFile file={file} load={() => messagingService.fileLink(chatId, file.id)} /></li>)}
    </ul>
  );
}
