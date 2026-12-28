import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { DecisionDialog } from '../../pages/Admin/AdminParts';
import { ReportButton } from '../blocks/ReportButton';
import { ConnectButton } from '../messaging/ConnectButton';
import { MessageButton } from '../messaging/MessageButton';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Skeleton } from '../ui/skeleton';
import { useAuthContext } from '../../contexts/AuthContext';
import { DIRECTORY_KEY, useDirectoryPerson } from '../../hooks/useDirectory';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { MESSAGING_KEY } from '../../hooks/useMessaging';
import { directoryService } from '../../services/directoryService';
import { messagingService } from '../../services/messagingService';
import { isSecurity } from '../../utils/userTypes';
import { PersonDetails } from './PersonDetails';

/** Someone of the directory, with what I can do: connect, write, report. The VOCHE Team can take them out. */
export function PersonDialog({ userId, onClose }: { userId: string | null; onClose: () => void }) {
  const { data: person, isLoading, error } = useDirectoryPerson(userId);
  const status = (error as { status?: number } | null)?.status;
  return (
    <Dialog open={!!userId} onOpenChange={open => { if (!open) onClose(); }}>
      <DialogContent className="grid-cols-[minmax(0,1fr)] sm:max-w-[520px]">
        {person ? (
          <>
            <div className="pr-8">
              <PersonDetails person={person} name={<DialogTitle className="break-words text-left text-lg leading-snug">{person.display_name}</DialogTitle>} />
            </div>
            {person.is_me ? (
              <p className="border-t border-border pt-4 text-sm text-muted-foreground">
                This is you, as other members see you. <Link to="/directory/me" className="font-medium text-primary-color hover:underline">Change my profile</Link>
              </p>
            ) : <Contact userId={person.user_id} name={person.display_name} onClose={onClose} />}
          </>
        ) : (
          <>
            <DialogHeader><DialogTitle>{isLoading ? 'Loading…' : 'Not in the directory'}</DialogTitle></DialogHeader>
            {isLoading ? <Skeleton className="h-32 w-full" /> : (
              <p role="alert" className="text-sm text-muted-foreground">
                {status === 404 ? "This person isn't in the directory, or you can't see them." : 'This profile could not be loaded. Please try again.'}
              </p>
            )}
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Contact({ userId, name, onClose }: { userId: string; name: string; onClose: () => void }) {
  const { user } = useAuthContext();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [takingOut, setTakingOut] = useState(false);
  // The same question as ConnectButton asks, so it is only sent once
  const { data: contact } = useQuery({
    queryKey: [...MESSAGING_KEY, 'person', userId],
    queryFn: () => messagingService.relationship(userId),
  });
  const takeOut = useMutation({
    mutationFn: (reason: string) => directoryService.takeOut(userId, reason),
    onSuccess: () => {
      toast.success(`${name} is no longer in the directory, and was told why.`);
      setTakingOut(false);
      onClose();
      queryClient.invalidateQueries({ queryKey: DIRECTORY_KEY });
    },
    onError: error => handleError(error, 'That could not be done.'),
  });

  return (
    <div className="space-y-3 border-t border-border pt-4">
      <div className="flex flex-wrap items-center gap-2">
        {contact?.can_message && <MessageButton userId={userId} />}
        <ConnectButton userId={userId} variant="default" />
        <span className="ml-auto flex flex-wrap items-center gap-1">
          {isSecurity(user) && <Button size="sm" variant="ghost" className="cursor-pointer text-muted-foreground" onClick={() => setTakingOut(true)}>Take out</Button>}
          <ReportButton type="user" id={userId} />
        </span>
      </div>
      {contact && !contact.can_message && <p className="text-xs text-muted-foreground">{contact.message_refusal}</p>}
      <DecisionDialog
        config={takingOut ? {
          title: `Take ${name} out of the directory?`,
          description: 'Other members can no longer find this person here. Their account stays as it is, and they can send another profile.',
          confirmLabel: 'Take out', destructive: true, reason: 'required', reasonHint: 'They read this',
        } : null}
        pending={takeOut.isPending}
        onCancel={() => setTakingOut(false)}
        onConfirm={({ reason }) => takeOut.mutate(reason)}
      />
    </div>
  );
}
