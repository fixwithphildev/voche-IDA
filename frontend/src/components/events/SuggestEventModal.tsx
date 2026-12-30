import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Button } from '../ui/button';
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
} from '../ui/dialog';
import { Plus, Calendar, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { useTheme } from '../../contexts/ThemeContext';
import { useAuthContext } from '../../contexts/AuthContext';
import { useErrorHandler } from '../../hooks/useErrorHandler';
import type { Space } from '../../services/communitySpaceService';
import { eventService } from '../../services/eventService';
import { today } from '../../utils/days';
import { EMPTY_EVENT, EventFields, eventReady, eventToSend } from './EventFields';
import { NO_RECORDING, RecordingFields, recordingReady } from './RecordingFields';

/** Suggest an event for all of VOCHE, or for one community (space). */
export function SuggestEventModal({ children, space }: { children?: React.ReactNode; space?: Space }) {
    const [open, setOpen] = useState(false);
    const { theme } = useTheme();
    const isDark = theme === 'dark';
    const { user } = useAuthContext();
    const { handleError } = useErrorHandler();
    const queryClient = useQueryClient();
    const atOnce = space ? space.can_moderate : user?.platform_role === 'admin'; // without approval

    const [form, setForm] = useState(EMPTY_EVENT);
    const [recording, setRecording] = useState(NO_RECORDING);
    // They can also add an event from before VOCHE, when there is a recording of it
    const isPast = atOnce && !!form.date && form.date < today();
    const isFormValid = eventReady(form, isPast) && (!isPast || recordingReady(recording));

    const suggest = useMutation({
        mutationFn: () => eventService.suggest({
            ...eventToSend(form, isPast),
            community_id: space?.community_id,
            ...(isPast && { virtual_link: undefined, recording_link: recording.link.trim(), people_agreed: true }),
        }),
        onSuccess: (event) => {
            queryClient.invalidateQueries({ queryKey: ['events'] });
            queryClient.invalidateQueries({ queryKey: ['community', 'spaces'] }); // how much waits for approval
            if (event.approval_status === 'approved') {
                toast.success('Event published', { description: `It is now listed in ${space?.name ?? 'Events'}.` });
            } else {
                toast.success('Event suggested', {
                    description: `${space ? 'A moderator' : 'An admin'} will review it. We'll notify you when it's published.`,
                    duration: 7000,
                });
            }
            setOpen(false);
            setForm(EMPTY_EVENT);
            setRecording(NO_RECORDING);
        },
        onError: (err) => handleError(err, 'Could not send your suggestion. Please try again.'),
    });

    const handleSubmit = (e: React.FormEvent) => {
        e.preventDefault();
        if (!isFormValid || suggest.isPending) return;
        suggest.mutate();
    };

    return (
        <Dialog open={open} onOpenChange={(next) => { if (!suggest.isPending) setOpen(next); }}>
            <DialogTrigger asChild>
                {children || (
                    <Button className="gap-2">
                        <Plus size={16} />
                        Suggest Event
                    </Button>
                )}
            </DialogTrigger>
            <DialogContent className={`sm:max-w-[540px] max-h-[90vh] overflow-y-auto border shadow-xl ${
                !isDark
                    ? "bg-white text-zinc-950 border-zinc-200"
                    : "bg-zinc-900 text-white border-zinc-800"
            }`}>
                <DialogHeader>
                    <div className="mx-auto bg-primary/10 p-3 rounded-full mb-2 text-primary">
                        <Calendar size={28} />
                    </div>
                    <DialogTitle className={`text-center text-xl font-bold ${!isDark ? 'text-zinc-950' : 'text-white'}`}>{space ? `${atOnce ? 'Add' : 'Suggest'} an event in ${space.name}` : 'Suggest an Event'}</DialogTitle>
                    <DialogDescription className={`text-center px-4 ${!isDark ? 'text-zinc-650' : 'text-zinc-350'}`}>
                        {space
                            ? `${space.visibility === 'public' ? 'Everyone can see it, on the page of this community.' : 'Only the people in this community can see it.'} ${atOnce ? 'It appears at once. You can also add a past event, with its recording.' : 'A moderator reads it first.'}`
                            : atOnce
                            ? 'As an admin, your event is published straight away. You can also add a past event, with its recording.'
                            : 'Know of an upcoming conference, webinar, or workshop? An admin reviews every suggestion before it is listed.'}
                    </DialogDescription>
                </DialogHeader>
                <form onSubmit={handleSubmit} className="space-y-4 py-2">
                    <EventFields value={form} onChange={setForm} past={isPast} minDate={atOnce ? undefined : today()} isNew />
                    {isPast && (
                        <div className="rounded-lg border border-border p-4 space-y-3">
                            <p className="text-sm font-medium">This event is over, so it needs a recording.</p>
                            <RecordingFields value={recording} onChange={setRecording} space={space?.name} />
                        </div>
                    )}
                    <DialogFooter className="pt-2">
                        <Button type="button" variant="ghost" onClick={() => setOpen(false)} disabled={suggest.isPending} className={`cursor-pointer ${!isDark ? 'text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100' : 'text-zinc-400 hover:text-white hover:bg-zinc-800'}`}>Cancel</Button>
                        <Button type="submit" className="gap-2 shadow-md cursor-pointer" disabled={!isFormValid || suggest.isPending}>
                            {suggest.isPending ? <Loader2 size={16} className="animate-spin" /> : <Plus size={16} />}
                            {atOnce ? 'Publish Event' : 'Submit Suggestion'}
                        </Button>
                    </DialogFooter>
                </form>
            </DialogContent>
        </Dialog>
    );
}
