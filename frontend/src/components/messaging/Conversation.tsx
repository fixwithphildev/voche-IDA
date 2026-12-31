import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Ban, Bell, BellOff, Loader2, Lock, LogOut, Paperclip, Pencil, Send, Trash2, UserMinus, UserPlus, Users } from 'lucide-react';
import { toast } from 'sonner';
import { ChosenFiles } from '../files/ChosenFiles';
import { PrivateFile } from '../files/PrivateFile';
import { Button } from '../ui/button';
import { Skeleton } from '../ui/skeleton';
import { Textarea } from '../ui/textarea';
import { TrustBadge } from '../blocks/TrustBadge';
import { ReportButton } from '../blocks/ReportButton';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { MESSAGING_KEY } from '../../hooks/useMessaging';
import { useLiveConnected } from '../../hooks/useNotifications';
import { messagingService } from '../../services/messagingService';
import { MAX_MESSAGE, type Message } from '../../types/messaging';
import { MAX_FILES, WITH_OFFICE, withChosen } from '../../utils/attachments';
import { formatTime } from '../../utils/date';
import { cn } from '../../lib/utils';
import { count } from '../../utils/count';
import { chatName } from './ChatList';
import { ConnectButton } from './ConnectButton';
import { AddPeopleDialog, RenameChatDialog } from './GroupChatDialogs';

function dayLabel(date: Date): string {
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  if (date.toDateString() === today.toDateString()) return 'Today';
  if (date.toDateString() === yesterday.toDateString()) return 'Yesterday';
  return date.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
}

/** One message. The sender can delete their own after confirming, and in the chat of a community its moderators too; nobody can edit. */
function Bubble({ message, showSender, canDelete, onDelete, deleting }: {
  message: Message; showSender: boolean; canDelete: boolean; onDelete: () => void; deleting: boolean;
}) {
  const [confirming, setConfirming] = useState(false);
  const mine = message.is_mine;
  const missing = message.file_count - message.files.length;
  return (
    <div className={cn('group flex flex-col max-w-[80%]', mine ? 'ml-auto items-end' : 'items-start')}>
      {showSender && !mine && (
        <span className="text-xs text-muted-foreground mb-0.5 px-1">{message.sender?.display_name ?? 'A member'}</span>
      )}
      <div className={cn('flex max-w-full items-center gap-1.5', confirming && 'flex-wrap', confirming && mine && 'justify-end')}>
        {canDelete && !message.is_deleted && (
          confirming ? (
            <span className={cn('flex items-center gap-1 text-xs', !mine && 'order-last')}>
              <span>Delete?</span>
              <button type="button" className="[@media(hover:none)]:p-2 font-semibold text-destructive cursor-pointer hover:underline" disabled={deleting}
                      onClick={() => { onDelete(); setConfirming(false); }}>Yes</button>
              <button type="button" className="[@media(hover:none)]:p-2 cursor-pointer hover:underline" onClick={() => setConfirming(false)}>No</button>
            </span>
          ) : (
            <button type="button" aria-label="Delete this message" onClick={() => setConfirming(true)}
                    className={cn('p-1 rounded text-muted-foreground opacity-0 group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100 [@media(hover:none)]:p-2 hover:text-destructive cursor-pointer', !mine && 'order-last')}>
              <Trash2 size={14} />
            </button>
          )
        )}
        <div className={cn(
          'min-w-0 space-y-2 rounded-2xl px-3.5 py-2 text-sm',
          message.is_deleted ? 'italic text-muted-foreground border border-dashed border-border'
            : mine ? 'bg-primary-color text-primary-foreground rounded-br-md' : 'bg-muted rounded-bl-md',
        )}>
          {(message.is_deleted || message.body) && <p className="whitespace-pre-wrap break-words">{message.is_deleted ? 'Message deleted' : message.body}</p>}
          {message.files.map(file => <PrivateFile key={file.id} file={file} load={() => messagingService.fileLink(message.channel_id, file.id)} />)}
          {missing > 0 && <p className="italic">{count(missing, 'file')} deleted with the account of who sent {missing === 1 ? 'it' : 'them'}</p>}
        </div>
        {!mine && !message.is_deleted && (
          <span className="opacity-0 group-hover:opacity-100 focus-within:opacity-100 [@media(hover:none)]:opacity-100 transition-opacity">
            <ReportButton type="message" id={message.id} iconOnly />
          </span>
        )}
      </div>
      <span className="text-[11px] text-muted-foreground mt-0.5 px-1">{formatTime(message.created_at)}</span>
    </div>
  );
}

interface ConversationProps {
  chatId: string;
  myId?: string;
  /** On small screens: back to the list. Without it the chat is part of another page: the one of its community. */
  onBack?: () => void;
}

/** A chat: its messages, the box to write in, and what you can do in it. */
export function Conversation({ chatId, myId, onBack }: ConversationProps) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const live = useLiveConnected();
  const [draft, setDraft] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [preparing, setPreparing] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const openChat = useRef(chatId);
  const [older, setOlder] = useState<Message[]>([]);
  const [hasOlder, setHasOlder] = useState<boolean | null>(null);
  const [showMembers, setShowMembers] = useState(false);
  const [confirm, setConfirm] = useState<'block' | 'leave' | null>(null);
  const [dialog, setDialog] = useState<'add' | 'rename' | null>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: MESSAGING_KEY });

  const chat = useQuery({ queryKey: [...MESSAGING_KEY, 'chat', chatId], queryFn: () => messagingService.chat(chatId), retry: false });
  const latest = useQuery({
    queryKey: [...MESSAGING_KEY, 'messages', chatId],
    queryFn: () => messagingService.messages(chatId),
    refetchInterval: live ? false : 10_000,
  });

  useEffect(() => {
    openChat.current = chatId;
    setOlder([]);
    setHasOlder(null);
    setDraft('');
    setFiles([]);
    setPreparing(false);
    setShowMembers(false);
    setConfirm(null);
    setDialog(null);
  }, [chatId]);

  const messages = useMemo(() => {
    const seen = new Set<string>();
    return [...older, ...(latest.data?.data ?? [])].filter(m => !seen.has(m.id) && seen.add(m.id));
  }, [older, latest.data]);
  const moreBefore = hasOlder ?? latest.data?.has_more ?? false;

  // Keep the latest message in view: only the chat scrolls, not the page around it
  const lastId = latest.data?.data.at(-1)?.id;
  const onScreen = !!chat.data; // the messages can be here before the chat itself
  useEffect(() => {
    if (lastId && logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [lastId, onScreen, chatId]);

  // Read as soon as it's on screen
  useEffect(() => {
    if (!lastId) return;
    messagingService.markRead(chatId).then(unread => {
      queryClient.setQueryData([...MESSAGING_KEY, 'unread'], unread);
      queryClient.invalidateQueries({ queryKey: [...MESSAGING_KEY, 'list'] });
    }).catch(() => undefined);
  }, [lastId, chatId, queryClient]);

  const loadOlder = useMutation({
    mutationFn: () => messagingService.messages(chatId, messages[0]?.id),
    onSuccess: page => {
      setOlder(current => [...page.data, ...current]);
      setHasOlder(page.has_more);
    },
    onError: (error) => handleError(error, 'Earlier messages could not be loaded.'),
  });

  const send = useMutation({
    mutationFn: (sent: { chatId: string; body: string; files: File[] }) => messagingService.send(sent.chatId, sent.body, sent.files),
    onSuccess: (_, sent) => {
      if (openChat.current === sent.chatId) { // files take a while: they may be writing in another chat by now
        setDraft('');
        setFiles([]);
      }
      queryClient.invalidateQueries({ queryKey: [...MESSAGING_KEY, 'messages', sent.chatId] });
      queryClient.invalidateQueries({ queryKey: [...MESSAGING_KEY, 'list'] });
    },
    onError: (error) => {
      handleError(error, 'Your message could not be sent.');
      queryClient.invalidateQueries({ queryKey: [...MESSAGING_KEY, 'chat', chatId] });
    },
  });

  const remove = useMutation({
    mutationFn: (messageId: string) => messagingService.deleteMessage(chatId, messageId),
    onSuccess: updated => {
      setOlder(current => current.map(m => (m.id === updated.id ? updated : m)));
      queryClient.invalidateQueries({ queryKey: [...MESSAGING_KEY, 'messages', chatId] });
      queryClient.invalidateQueries({ queryKey: [...MESSAGING_KEY, 'list'] });
    },
    onError: (error) => handleError(error, 'The message could not be deleted.'),
  });

  const other = chat.data?.channel_type === 'direct' ? chat.data.members.find(m => m.person.id !== myId)?.person : undefined;

  const block = useMutation({
    mutationFn: () => messagingService.block(other!.id),
    onSuccess: () => { toast.success(`You blocked ${other?.display_name}. They aren't told.`); setConfirm(null); refresh(); },
    onError: (error) => handleError(error, 'Could not block this person.'),
  });

  const leave = useMutation({
    mutationFn: (userId: string) => messagingService.removeMember(chatId, userId),
    onSuccess: (_, userId) => {
      if (userId === myId) {
        toast.success('You left the group chat');
        onBack?.();
      } else {
        toast.success('Taken out of the group chat');
      }
      setConfirm(null);
      refresh();
    },
    onError: (error) => handleError(error, 'That could not be done.'),
  });

  const setQuiet = useMutation({
    mutationFn: (quiet: boolean) => messagingService.setQuiet(chatId, quiet),
    onSuccess: (_, quiet) => {
      toast.success(quiet ? 'Notifications are off for this chat' : 'Notifications are on for this chat', {
        description: quiet ? 'No pop-ups or emails, and it is not counted in the menu.' : undefined,
      });
      refresh();
    },
    onError: (error) => handleError(error, 'That could not be changed.'),
  });

  const canSend = !!(draft.trim() || files.length) && !send.isPending && !preparing;
  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    if (canSend) send.mutate({ chatId, body: draft.trim(), files });
  };
  const addFiles = async (input: HTMLInputElement) => {
    const chosen = Array.from(input.files ?? []);
    input.value = '';
    setPreparing(true);
    const next = await withChosen(files, chosen, WITH_OFFICE);
    if (openChat.current !== chatId) return; // they went to another chat meanwhile: never send it there
    setFiles(next);
    setPreparing(false);
  };
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  };

  if (chat.isLoading) {
    return <div className="p-4 space-y-3">{[0, 1, 2].map(i => <Skeleton key={i} className="h-10 w-2/3 rounded-2xl" />)}</div>;
  }
  if (chat.isError || !chat.data) {
    return (
      <div className="p-8 text-center text-sm text-muted-foreground space-y-2">
        <p>This chat isn't available.</p>
        {onBack && <Button variant="outline" size="sm" className="cursor-pointer" onClick={onBack}><ArrowLeft /> Back to chats</Button>}
      </div>
    );
  }

  const data = chat.data;
  const group = data.channel_type !== 'direct';
  const iRunIt = data.my_role === 'owner';
  // The chat of a Request ends with its author in it. One that members started goes on without who started it
  const canLeave = data.channel_type === 'member_group' || (data.channel_type === 'group_chat' && !iRunIt);
  const BellIcon = data.is_quiet ? BellOff : Bell;
  let lastDay = '';

  return (
    <div data-chat={chatId} className="flex flex-col h-full min-h-0">
      {/* Header */}
      <div className="flex flex-wrap items-center gap-x-1 gap-y-2 px-4 py-3 border-b border-border">
        {onBack && (
          <button type="button" onClick={onBack} className="lg:hidden p-1 rounded hover:bg-muted cursor-pointer" aria-label="Back to chats">
            <ArrowLeft size={18} />
          </button>
        )}
        <div className="min-w-[min(140px,100%)] flex-1 pr-2">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <h2 className="min-w-0 line-clamp-2 break-words font-semibold">{chatName(data, myId)}</h2>
            {other && <TrustBadge label={other.trust_label} />}
          </div>
          {data.request && (
            <Link to={`/requests/${data.request.id}`} className="block truncate text-xs text-teal-color hover:underline">
              About: {data.request.title}
            </Link>
          )}
          {data.community && onBack && (
            <Link to={`/community/${data.community.slug}`} className="block truncate text-xs text-teal-color hover:underline">Open its page</Link>
          )}
        </div>
        {data.community && ( // who is in it: on its own page
          <span className="flex items-center gap-2 px-2 text-sm" title={`${data.member_count} in this chat`}>
            <Users size={16} aria-hidden="true" />{data.member_count}<span className="sr-only"> in this chat</span>
          </span>
        )}
        {group && !data.community && (
          <Button size="sm" variant="ghost" className="cursor-pointer" aria-expanded={showMembers} aria-label={`${data.member_count} in this chat`} onClick={() => setShowMembers(v => !v)}>
            <Users /> {data.member_count}
          </Button>
        )}
        {other && <ConnectButton userId={other.id} />}
        {other && (
          <Button size="sm" variant="ghost" className="cursor-pointer text-muted-foreground" onClick={() => setConfirm('block')}>
            <Ban /> Block
          </Button>
        )}
        {other && <ReportButton type="user" id={other.id} iconOnly />}
        <Button size="sm" variant="ghost" className="cursor-pointer text-muted-foreground" aria-pressed={data.is_quiet} aria-label="Turn notifications off"
                title={data.is_quiet ? 'Notifications are off. Click to turn them on' : 'Turn notifications off'} disabled={setQuiet.isPending} onClick={() => setQuiet.mutate(!data.is_quiet)}>
          <BellIcon />
        </Button>
        {canLeave && (
          <Button size="sm" variant="ghost" className="cursor-pointer text-muted-foreground" onClick={() => { setShowMembers(false); setConfirm('leave'); }}>
            <LogOut /> Leave
          </Button>
        )}
      </div>

      {confirm && (
        <div role="alertdialog" aria-label="Confirm" className="mx-4 mt-3 rounded-lg border border-border p-3 text-sm space-y-2">
          <p>
            {confirm === 'block'
              ? `Block ${other?.display_name}? Neither of you can write to the other, and any connection ends. They aren't told.`
              : data.member_count === 1 ? 'Leave this group chat? You are the last one in it, so it is deleted with everything in it.'
                : `Leave this group chat? What you wrote stays. ${iRunIt ? 'The person who has been in it longest runs it then, and only they' : 'Only the person who runs it'} can add you again.`}
          </p>
          <div className="flex gap-2">
            <Button size="sm" variant="destructive" className="cursor-pointer" disabled={block.isPending || leave.isPending}
                    onClick={() => (confirm === 'block' ? block.mutate() : leave.mutate(myId!))}>
              {confirm === 'block' ? 'Block' : 'Leave'}
            </Button>
            <Button size="sm" variant="ghost" className="cursor-pointer" onClick={() => setConfirm(null)}>Cancel</Button>
          </div>
        </div>
      )}

      {showMembers && data.channel_type === 'member_group' && iRunIt && (
        <div className="mx-4 mt-3 flex flex-wrap gap-2">
          <Button size="sm" variant="outline" className="cursor-pointer" onClick={() => setDialog('add')}><UserPlus /> Add people</Button>
          <Button size="sm" variant="outline" className="cursor-pointer" onClick={() => setDialog('rename')}><Pencil /> Change the name</Button>
        </div>
      )}
      {showMembers && group && !data.community && (
        <ul className="mx-4 mt-3 max-h-52 shrink-0 overflow-y-auto rounded-lg border border-border divide-y divide-border text-sm" aria-label="Members">
          {data.members.map(member => (
            <li key={member.person.id} className="flex flex-wrap items-center gap-x-2 gap-y-1 px-3 py-2">
              <span className="min-w-0 break-words font-medium">{member.person.display_name}</span>
              <TrustBadge label={member.person.trust_label} />
              {member.role === 'owner' && <span className="text-xs text-muted-foreground">Runs this chat</span>}
              <span className="ml-auto flex items-center gap-1">
                {iRunIt && member.role !== 'owner' && (
                  <Button size="sm" variant="ghost" className="cursor-pointer text-muted-foreground" aria-label={`Take ${member.person.display_name} out`}
                          disabled={leave.isPending} onClick={() => leave.mutate(member.person.id)}>
                    <UserMinus /> Take out
                  </Button>
                )}
                {member.person.id !== myId && <ReportButton type="user" id={member.person.id} iconOnly />}
              </span>
            </li>
          ))}
        </ul>
      )}

      {/* Messages */}
      <div ref={logRef} className="flex-1 min-h-0 overflow-y-auto px-4 py-4 space-y-3" role="log" aria-live="polite" aria-label="Messages">
        {moreBefore && (
          <div className="text-center">
            <Button size="sm" variant="ghost" className="cursor-pointer" disabled={loadOlder.isPending} onClick={() => loadOlder.mutate()}>
              {loadOlder.isPending && <Loader2 className="animate-spin" />} Load earlier messages
            </Button>
          </div>
        )}
        {latest.isLoading ? (
          <Skeleton className="h-10 w-1/2 rounded-2xl" />
        ) : messages.length === 0 ? (
          <p className="text-center text-sm text-muted-foreground py-8">No messages yet. Say hello.</p>
        ) : messages.map((message, index) => {
          const day = dayLabel(new Date(message.created_at));
          const showDay = day !== lastDay;
          lastDay = day;
          const previous = messages[index - 1];
          const showSender = group && (!previous || previous.sender?.id !== message.sender?.id || showDay);
          return (
            <div key={message.id}>
              {showDay && <p className="text-center text-xs text-muted-foreground my-2">{day}</p>}
              <Bubble message={message} showSender={showSender} deleting={remove.isPending} canDelete={message.is_mine || data.can_moderate}
                      onDelete={() => remove.mutate(message.id)} />
            </div>
          );
        })}
      </div>

      {/* Writing */}
      {data.can_send === false ? (
        <p className="border-t border-border px-4 py-3 text-sm text-muted-foreground flex gap-2">
          <Lock size={16} className="shrink-0 mt-0.5" aria-hidden="true" /> {data.send_refusal ?? "You can't write in this chat."}
        </p>
      ) : (
        <form onSubmit={submit} className="border-t border-border p-3 space-y-2">
          <ChosenFiles files={files} onChange={setFiles} />
          <div className="flex items-end gap-2">
            <input ref={picker} type="file" multiple accept={WITH_OFFICE} className="hidden" aria-hidden="true" tabIndex={-1} onChange={e => addFiles(e.target)} />
            <Button type="button" variant="ghost" className="px-2.5 cursor-pointer" disabled={preparing || send.isPending || files.length >= MAX_FILES}
                    aria-label="Attach files" title="Up to 3 files of 5 MB: PDF, pictures, Word, Excel or PowerPoint" onClick={() => picker.current?.click()}>
              {preparing ? <Loader2 className="animate-spin" /> : <Paperclip />}
            </Button>
            <div className="flex-1 min-w-0">
              <Textarea
                rows={2}
                maxLength={MAX_MESSAGE}
                value={draft}
                onChange={e => setDraft(e.target.value)}
                onKeyDown={onKeyDown}
                placeholder="Write a message. Enter sends, Shift+Enter starts a new line."
                aria-label="Message"
                className="resize-none"
              />
              {draft.length > MAX_MESSAGE - 200 && (
                <p className="text-xs text-muted-foreground mt-1">{draft.length} of {MAX_MESSAGE} characters</p>
              )}
            </div>
            <Button type="submit" className="cursor-pointer" disabled={!canSend} aria-label="Send">
              {send.isPending ? <Loader2 className="animate-spin" /> : <Send />}
            </Button>
          </div>
        </form>
      )}
      {data.channel_type === 'member_group' && iRunIt && (
        <>
          <AddPeopleDialog chat={data} open={dialog === 'add'} onClose={() => setDialog(null)} />
          <RenameChatDialog chat={data} open={dialog === 'rename'} onClose={() => setDialog(null)} />
        </>
      )}
    </div>
  );
}
