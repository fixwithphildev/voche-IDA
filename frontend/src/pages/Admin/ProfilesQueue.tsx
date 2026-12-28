import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, UserCheck, XCircle } from 'lucide-react';
import { toast } from 'sonner';
import { PersonDetails } from '../../components/directory/PersonDetails';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { useAuthContext } from '../../contexts/AuthContext';
import { DIRECTORY_KEY } from '../../hooks/useDirectory';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { directoryService } from '../../services/directoryService';
import type { WaitingProfile } from '../../types/directory';
import { DecisionDialog, EmptyState, LoadingCards, type DecisionConfig } from './AdminParts';
import { timeAgo } from './adminUtils';

type Decision = 'approve' | 'reject';

const config = (name: string, decision: Decision): DecisionConfig => decision === 'approve'
  ? { title: `Add ${name} to the directory?`, description: 'Signed-in members can find this person in the directory, and they are told.', confirmLabel: 'Approve', reason: 'none' }
  : {
      title: `Refuse the profile of ${name}?`, description: 'They read your reason, and can change their profile and send it again.',
      confirmLabel: 'Refuse', destructive: true, reason: 'required',
    };

/** People who want to be in the directory. The team reads what they wrote first. */
export default function ProfilesQueue() {
  const { user } = useAuthContext();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [asked, setAsked] = useState<{ profile: WaitingProfile; decision: Decision } | null>(null);
  const [dialog, setDialog] = useState<DecisionConfig | null>(null);
  const waiting = useQuery({ queryKey: ['admin', 'profiles'], queryFn: directoryService.waiting });

  const ask = (profile: WaitingProfile, decision: Decision) => {
    setAsked({ profile, decision });
    setDialog(config(profile.display_name, decision));
  };
  const decide = useMutation({
    mutationFn: ({ profile, decision, reason }: { profile: WaitingProfile; decision: Decision; reason: string }) =>
      directoryService.decide(profile.user_id, { decision, reason: decision === 'reject' ? reason : undefined, submitted_at: profile.submitted_at }),
    onSuccess: (_, { profile, decision }) =>
      toast.success(decision === 'approve' ? `${profile.display_name} is in the directory now, and was told.` : `${profile.display_name} was told why.`),
    onError: error => handleError(error, 'Could not save the decision.'),
    onSettled: () => {
      setDialog(null);
      // Also after an error: they may have changed their profile, or someone else decided
      queryClient.invalidateQueries({ queryKey: ['admin'] });
      queryClient.invalidateQueries({ queryKey: DIRECTORY_KEY });
    },
  });

  if (waiting.isLoading) return <LoadingCards />;
  if (!waiting.data) return <p role="alert" className="text-sm text-muted-foreground">The profiles could not be loaded. Please try again.</p>;
  if (!waiting.data.data.length) {
    return <EmptyState icon={<UserCheck size={28} />} title="No profiles are waiting" text="People who want to be in the directory appear here." />;
  }
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Check that the text fits the Code of Conduct, and has no advertising, phone numbers or health details of others.
        {waiting.data.total > waiting.data.data.length && ` These are the ${waiting.data.data.length} oldest of ${waiting.data.total}.`}
      </p>
      <ul className="space-y-4">
        {waiting.data.data.map(profile => (
          <li key={profile.user_id}>
            <Card className="space-y-4 p-5">
              <PersonDetails person={profile} />
              <p className="break-words text-xs text-muted-foreground">Sent {timeAgo(profile.submitted_at)} · {profile.email}</p>
              {profile.user_id === user?.id ? (
                <p className="text-sm text-muted-foreground">This is your own profile. Someone else in the team decides about it.</p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" className="cursor-pointer gap-1.5" aria-label={`Approve ${profile.display_name}`} onClick={() => ask(profile, 'approve')}><CheckCircle2 size={16} /> Approve</Button>
                  <Button size="sm" variant="outline" className="cursor-pointer gap-1.5" aria-label={`Refuse ${profile.display_name}`} onClick={() => ask(profile, 'reject')}><XCircle size={16} /> Refuse</Button>
                </div>
              )}
            </Card>
          </li>
        ))}
      </ul>
      <DecisionDialog
        config={dialog}
        pending={decide.isPending}
        onCancel={() => setDialog(null)}
        onConfirm={({ reason }) => asked && decide.mutate({ ...asked, reason })}
      />
    </div>
  );
}
