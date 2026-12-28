import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Download, Loader2 } from 'lucide-react';
import { Button } from '../ui/button';
import { Card } from '../ui/card';
import { Skeleton } from '../ui/skeleton';
import { Switch } from '../ui/switch';
import { useAuthContext } from '../../contexts/AuthContext';
import { useMyDirectoryProfile } from '../../hooks/useDirectory';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import { MESSAGING_KEY } from '../../hooks/useMessaging';
import { messagingService } from '../../services/messagingService';
import { userService } from '../../services/userService';
import { MESSAGE_PERMISSIONS } from '../../types/messaging';

const LISTED = {
    listed: 'You are in it: signed-in members can find you.',
    pending: "Your profile is waiting for the VOCHE Team. Other members can't find you yet.",
    refused: "You aren't in it: the VOCHE Team asks you to change your profile.",
};

/** Only choices the server applies. Who can message me and the directory are changed on their own pages, and shown here. */
export function PrivacySettings() {
    const queryClient = useQueryClient();
    const { user } = useAuthContext();
    const { handleError } = useErrorHandler();
    const messaging = useQuery({ queryKey: [...MESSAGING_KEY, 'settings'], queryFn: messagingService.settings });
    const directory = useMyDirectoryProfile();

    const save = useMutation({
        mutationFn: (show: boolean) => userService.updateProfile({ show_organization: show }),
        onSuccess: (updated) => {
            queryClient.setQueryData(['auth', 'me'], updated);
            toast.success('Saved');
        },
        onError: (error) => handleError(error, 'Your choice could not be saved.'),
    });

    const download = useMutation({
        mutationFn: userService.downloadMyData,
        onSuccess: () => toast.success('Your data is in your downloads.', { description: 'Open my-data.html in the ZIP file to read it.' }),
        onError: (error) => handleError(error, 'Your data could not be downloaded. Please try again.'),
    });

    const permission = messaging.data && MESSAGE_PERMISSIONS[messaging.data.message_permission];

    return (
        <Card className="p-6 border-border/60 shadow-sm">
            <div className="mb-6">
                <h2 className="text-lg font-semibold mb-1">Privacy Settings</h2>
                <p className="text-sm text-muted-foreground">Choose what other people can see, and who can write to you.</p>
            </div>
            <div className="space-y-6">
                <div className="flex items-start justify-between gap-4">
                    <div className="space-y-0.5">
                        <div id="show-organization" className="font-medium">Show my organisations</div>
                        <div id="show-organization-hint" className="text-sm text-muted-foreground">
                            List me as a member of my organisations and working groups. Their admins can always see you, and
                            Requests you post for an organisation still show its name.
                        </div>
                    </div>
                    {user ? (
                        <Switch
                            aria-labelledby="show-organization"
                            aria-describedby="show-organization-hint"
                            checked={save.isPending ? save.variables : user.show_organization}
                            disabled={save.isPending}
                            onCheckedChange={(show) => save.mutate(show)}
                        />
                    ) : <Skeleton className="h-6 w-11 shrink-0 rounded-full" />}
                </div>

                <div className="flex items-start justify-between gap-4">
                    <div className="space-y-0.5">
                        <div className="font-medium">Who can start a chat with me</div>
                        {messaging.isLoading ? <Skeleton className="h-5 w-56" /> : (
                            <div className="text-sm text-muted-foreground">
                                {permission ? `${permission.label}. ${permission.hint}` : 'Your current choice could not be loaded.'}
                            </div>
                        )}
                    </div>
                    <Link
                        to="/messages?tab=connections"
                        aria-label="Change who can start a chat with me"
                        className="shrink-0 text-sm font-medium text-primary-color hover:underline"
                    >
                        Change
                    </Link>
                </div>

                <div className="flex items-start justify-between gap-4">
                    <div className="space-y-0.5">
                        <div className="font-medium">People directory</div>
                        {directory.isLoading ? <Skeleton className="h-5 w-56" /> : (
                            <div className="text-sm text-muted-foreground">
                                {!directory.data ? 'Your current choice could not be loaded.'
                                    : directory.data.status ? LISTED[directory.data.status] : "You aren't in it. Nobody is without asking for it."}
                            </div>
                        )}
                    </div>
                    <Link
                        to="/directory/me"
                        aria-label="Change my profile in the people directory"
                        className="shrink-0 text-sm font-medium text-primary-color hover:underline"
                    >
                        Change
                    </Link>
                </div>

                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                    <div className="space-y-0.5">
                        <div className="font-medium">Download my data</div>
                        <div className="text-sm text-muted-foreground">
                            A copy of what VOCHE keeps about you, such as your profile, posts and messages. Keep the file in a
                            safe place.
                        </div>
                    </div>
                    <Button variant="outline" size="sm" className="gap-2 shrink-0 self-start" disabled={download.isPending} onClick={() => download.mutate()}>
                        {download.isPending ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}
                        {download.isPending ? 'Preparing...' : 'Download'}
                    </Button>
                </div>
            </div>
        </Card>
    );
}
