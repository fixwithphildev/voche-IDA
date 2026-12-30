import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { MESSAGING_KEY } from '../../hooks/useMessaging';
import { messagingService } from '../../services/messagingService';
import { MAX_CHAT_NAME, MAX_GROUP, type Chat } from '../../types/messaging';
import { userTypeLabel } from '../../utils/userTypes';
import { TrustBadge } from '../blocks/TrustBadge';
import { count } from '../community/spaceInfo';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Input } from '../ui/input';
import { Label } from '../ui/label';

const SEARCH_FROM = 8; // with fewer connections, the list is short enough

/** Choose some of my connections: the server accepts nobody else. */
function ConnectionPicker({ id, chosen, onChange, without = [], most }: {
  id: string; chosen: string[]; onChange: (ids: string[]) => void; without?: string[]; most: number;
}) {
  const [search, setSearch] = useState('');
  const connections = useQuery({ queryKey: [...MESSAGING_KEY, 'connections'], queryFn: messagingService.connections });
  const people = (connections.data ?? []).map(connection => connection.person).filter(person => !without.includes(person.id))
    .sort((one, other) => one.display_name.localeCompare(other.display_name));
  const shown = people.filter(person => person.display_name.toLowerCase().includes(search.trim().toLowerCase()));

  if (connections.isLoading) return <p className="text-sm text-muted-foreground">Loading your connections...</p>;
  if (connections.isError) return <p role="alert" className="text-sm">Your connections could not be loaded. Please try again later.</p>;
  if (people.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        {without.length > 0 ? 'All your connections are in it already.' : 'You have no connections yet.'} You can find people
        in the <Link to="/directory" className="text-primary-color underline">people directory</Link> and ask them to connect.
      </p>
    );
  }
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium">People{chosen.length > 0 && ` (${chosen.length} chosen)`}</legend>
      {people.length >= SEARCH_FROM && (
        <Input id={`${id}-search`} type="search" aria-label="Search your connections" placeholder="Search your connections" value={search} onChange={e => setSearch(e.target.value)} />
      )}
      {shown.length === 0 ? <p className="text-sm text-muted-foreground" role="status">None of your connections has this name.</p> : (
        <div className="max-h-56 divide-y divide-border overflow-y-auto rounded-lg border border-border">
          {shown.map(person => {
            const isChosen = chosen.includes(person.id);
            return (
              <label key={person.id} className="flex cursor-pointer items-center gap-3 px-3 py-2.5 text-sm hover:bg-muted/50">
                <input
                  type="checkbox" className="h-4 w-4 shrink-0 cursor-pointer accent-primary-color" checked={isChosen} disabled={!isChosen && chosen.length >= most}
                  onChange={() => onChange(isChosen ? chosen.filter(other => other !== person.id) : [...chosen, person.id])}
                />
                <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="min-w-0 break-words font-medium">{person.display_name}</span>
                  {person.user_type && <span className="text-xs text-muted-foreground">{userTypeLabel(person.user_type)}</span>}
                  <TrustBadge label={person.trust_label} />
                </span>
              </label>
            );
          })}
        </div>
      )}
      {chosen.length >= most && <p className="text-xs text-muted-foreground" role="status">A group chat can have at most {MAX_GROUP} people.</p>}
    </fieldset>
  );
}

function ChatDialog({ title, text, yes, ready, pending, open, onClose, onYes, children }: {
  title: string; text: string; yes: string; ready: boolean; pending: boolean; open: boolean; onClose: () => void; onYes: () => void; children: ReactNode;
}) {
  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (ready && !pending) onYes();
  };
  return (
    <Dialog open={open} onOpenChange={next => { if (!next && !pending) onClose(); }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-[480px]">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{text}</DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-5">
          {children}
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={onClose} disabled={pending}>Cancel</Button>
            <Button type="submit" className="cursor-pointer gap-2" disabled={pending || !ready}>
              {pending && <Loader2 size={16} className="animate-spin" />}{yes}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ChatName({ id, value, onChange }: { id: string; value: string; onChange: (name: string) => void }) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>Name</Label>
      <Input id={id} required maxLength={MAX_CHAT_NAME} value={value} onChange={e => onChange(e.target.value)} />
    </div>
  );
}

/** A chat with some of my connections, without a Request. */
export function NewGroupChatDialog({ open, onClose, onStarted }: { open: boolean; onClose: () => void; onStarted: (chat: Chat) => void }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [name, setName] = useState('');
  const [chosen, setChosen] = useState<string[]>([]);

  useEffect(() => {
    if (open) {
      setName('');
      setChosen([]);
    }
  }, [open]);

  const start = useMutation({
    mutationFn: () => messagingService.createGroup({ memberIds: chosen, title: name.trim() }),
    onSuccess: async chat => {
      await queryClient.invalidateQueries({ queryKey: MESSAGING_KEY }); // it must be in the list straight away
      onStarted(chat);
    },
    onError: (error) => handleError(error, 'The group chat could not be started.'),
  });

  return (
    <ChatDialog
      title="New group chat" text="With people you are connected with. Only the people in it can see it. You run it: you can add people, take them out and change its name."
      yes="Start the chat" ready={!!name.trim() && chosen.length > 0} pending={start.isPending} open={open} onClose={onClose} onYes={() => start.mutate()}
    >
      <ChatName id="group-chat-name" value={name} onChange={setName} />
      <ConnectionPicker id="group-chat" chosen={chosen} onChange={setChosen} most={MAX_GROUP - 1} />
    </ChatDialog>
  );
}

export function AddPeopleDialog({ chat, open, onClose }: { chat: Chat; open: boolean; onClose: () => void }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [chosen, setChosen] = useState<string[]>([]);

  useEffect(() => {
    if (open) setChosen([]);
  }, [open]);

  const add = useMutation({
    mutationFn: () => messagingService.addMembers(chat.id, chosen),
    onSuccess: () => {
      toast.success(`${count(chosen.length, 'person', 'people')} added`);
      queryClient.invalidateQueries({ queryKey: MESSAGING_KEY });
      onClose();
    },
    onError: (error) => handleError(error, 'They could not be added.'),
  });

  return (
    <ChatDialog
      title="Add people" text="They get a notification, and can also read what was written before."
      yes="Add them" ready={chosen.length > 0} pending={add.isPending} open={open} onClose={onClose} onYes={() => add.mutate()}
    >
      <ConnectionPicker id="add-people" chosen={chosen} onChange={setChosen} without={chat.members.map(member => member.person.id)} most={MAX_GROUP - chat.member_count} />
    </ChatDialog>
  );
}

export function RenameChatDialog({ chat, open, onClose }: { chat: Chat; open: boolean; onClose: () => void }) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [name, setName] = useState('');

  useEffect(() => {
    if (open) setName(chat.title ?? '');
  }, [open, chat.title]);

  const rename = useMutation({
    mutationFn: () => messagingService.renameChat(chat.id, name.trim()),
    onSuccess: () => {
      toast.success('The name is changed');
      queryClient.invalidateQueries({ queryKey: MESSAGING_KEY });
      onClose();
    },
    onError: (error) => handleError(error, 'The name could not be changed.'),
  });

  return (
    <ChatDialog
      title="Change the name" text="Everyone in the chat sees the new name."
      yes="Save" ready={!!name.trim() && name.trim() !== chat.title} pending={rename.isPending} open={open} onClose={onClose} onYes={() => rename.mutate()}
    >
      <ChatName id="chat-name" value={name} onChange={setName} />
    </ChatDialog>
  );
}
