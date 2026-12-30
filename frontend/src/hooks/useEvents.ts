import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { eventService } from '../services/eventService';
import { toast } from 'sonner';
import { useErrorHandler } from './useErrorHandler';
import { useAuthContext } from '../contexts/AuthContext';
import type { EventSuggestion } from '../types/db';

export function useEvents() {
  return useQuery({
    queryKey: ['events'],
    queryFn: () => eventService.getAll(),
    staleTime: 5 * 60 * 1000,
  });
}

/**
 * The events the logged-in user is registered for, as a set of ids.
 * The events list itself doesn't say, so pages combine the two.
 */
export function useMyEventIds() {
  const { isAuthenticated } = useAuthContext();
  const query = useQuery({
    queryKey: ['events', 'mine'],
    queryFn: eventService.getMyEventIds,
    enabled: isAuthenticated,
    staleTime: 60 * 1000,
  });
  return new Set(isAuthenticated ? query.data ?? [] : []);
}

/** Register for an event, or cancel, from a list of events. */
export function useToggleRegistration() {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: ({ id, registered }: { id: string; registered: boolean }) =>
      registered ? eventService.cancelRegistration(id) : eventService.register(id),
    onSuccess: (_, { id, registered }) => {
      if (registered) toast.info('Registration Cancelled');
      else toast.success('Registration Successful', { description: 'You have been registered!' });
      queryClient.invalidateQueries({ queryKey: ['events'] });
      queryClient.invalidateQueries({ queryKey: ['event', id] });
    },
    onError: (err, { registered }) =>
      handleError(err, registered ? 'Could not cancel. Please try again.' : 'Could not register. Please try again.'),
  });
}

export function useEventById(id?: string) {
  const { user } = useAuthContext();
  return useQuery({
    queryKey: ['event', id, user?.id], // the link to join is not for everyone, so signing in loads it again
    queryFn: () => eventService.getById(id!),
    enabled: !!id,
  });
}

export function useRegisterEvent(id?: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();

  return useMutation({
    mutationFn: () => eventService.register(id!),
    onSuccess: () => {
      toast.success('Registration Successful', {
        description: 'You have been registered!',
      });
      queryClient.invalidateQueries({ queryKey: ['events'] });
      queryClient.invalidateQueries({ queryKey: ['event', id] });
    },
    onError: (err) => {
      handleError(err, 'Could not register. Please try again.');
    },
  });
}

export function useCancelRegistration(id?: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();

  return useMutation({
    mutationFn: () => eventService.cancelRegistration(id!),
    onSuccess: () => {
      toast.info('Registration Cancelled', {
        description: 'You are no longer registered.',
      });
      queryClient.invalidateQueries({ queryKey: ['events'] });
      queryClient.invalidateQueries({ queryKey: ['event', id] });
    },
    onError: (err) => {
      handleError(err, 'Could not cancel. Please try again.');
    },
  });
}

const peopleTold = (count: number) =>
  count ? `${count} ${count === 1 ? 'person' : 'people'} got a notification.` : undefined;

// The rest is for the VOCHE Team, and in a community also for its moderators

export function useWhoRegistered(id: string, enabled: boolean) {
  return useQuery({ queryKey: ['event', id, 'registered'], queryFn: () => eventService.whoRegistered(id), enabled });
}

/** Saves something about an event, and loads it again. Its recording and slides are resources too. */
function useEventAction<Input, Result>(id: string, options: {
  action: (input: Input) => Promise<Result>; done: (result: Result) => void; failed: string;
}) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: options.action,
    onSuccess: (result) => {
      options.done(result);
      [['events'], ['event', id], ['resources'], ['resource']].forEach(queryKey => queryClient.invalidateQueries({ queryKey }));
    },
    onError: (err) => handleError(err, options.failed),
  });
}

/** Correct an event. */
export const useChangeEvent = (id: string) => useEventAction(id, {
  action: (event: EventSuggestion) => eventService.change(id, event),
  done: ({ people_told }) => toast.success('Event changed', { description: peopleTold(people_told) }),
  failed: 'Could not save the changes. Please try again.',
});

/** Call an event off. */
export const useCancelEvent = (id: string) => useEventAction(id, {
  action: (reason: string) => eventService.cancel(id, reason),
  done: ({ people_told }) => toast.success('Event cancelled', { description: peopleTold(people_told) }),
  failed: 'Could not cancel the event. Please try again.',
});

const onThePage = (people_told: number) => people_told
  ? `On the event's page and in Resources. We told ${people_told} ${people_told === 1 ? 'person' : 'people'} who registered.`
  : "On the event's page and in Resources.";

/** Add or correct the link to a recording. */
export const useSetRecording = (id: string) => useEventAction(id, {
  action: (link: string) => eventService.setRecording(id, link),
  done: ({ people_told }) => toast.success('Recording saved', { description: onThePage(people_told) }),
  failed: 'Could not save the recording. Please try again.',
});

export const useRemoveRecording = (id: string) => useEventAction(id, {
  action: (_: void) => eventService.removeRecording(id),
  done: () => toast.success('Recording removed', { description: 'The link is no longer on VOCHE. The video itself is still where you put it.' }),
  failed: 'Could not remove the recording. Please try again.',
});

/** Add or replace the slides. */
export const useSetSlides = (id: string) => useEventAction(id, {
  action: (slides: { file: File } | { link: string }) => eventService.setSlides(id, slides),
  done: ({ people_told }) => toast.success('Slides saved', { description: onThePage(people_told) }),
  failed: 'Could not save the slides. Please try again.',
});

export const useRemoveSlides = (id: string) => useEventAction(id, {
  action: (_: void) => eventService.removeSlides(id),
  done: () => toast.success('Slides removed'),
  failed: 'Could not remove the slides. Please try again.',
});
