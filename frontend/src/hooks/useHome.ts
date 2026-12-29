import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuthContext } from '../contexts/AuthContext';
import { homeService, type CalendarEvent, type CalendarLink } from '../services/homeService';
import { addDays } from '../utils/days';
import { dayForMe } from '../utils/events';
import { useErrorHandler } from './useErrorHandler';

/** What is new for the member who is signed in, a page at a time. */
export function useFeed(onlyMine: boolean) {
  const { user } = useAuthContext();
  return useInfiniteQuery({
    queryKey: ['home', user?.id, 'feed', onlyMine],
    queryFn: ({ pageParam }) => homeService.feed(onlyMine, pageParam),
    initialPageParam: 1,
    getNextPageParam: (last, pages) => (last.has_more ? pages.length + 1 : undefined),
    enabled: !!user,
  });
}

// Where the visitor is, an evening in America can be after a morning in Asia with a later date
const inOrder = (events: CalendarEvent[]) => [...events]
  .sort((a, b) => dayForMe(a).localeCompare(dayForMe(b)) || (a.starts_at ?? '').localeCompare(b.starts_at ?? ''));

/** The events on their calendar on these days. Starts with 'events', so that registering for one updates it. */
export function useCalendar(from: string, to: string) {
  const { user } = useAuthContext();
  return useQuery({
    queryKey: ['events', 'calendar', user?.id, from, to],
    // An event can be a day earlier or later where the visitor is
    queryFn: () => homeService.calendar(addDays(from, -1), addDays(to, 1)),
    select: inOrder,
    placeholderData: keepPreviousData,
    enabled: !!user,
  });
}

/** The private link to their calendar. change(true) makes a new one, change(false) stops it. */
export function useCalendarLink() {
  const { user } = useAuthContext();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const key = ['home', user?.id, 'calendar-link'];
  const link = useQuery({ queryKey: key, queryFn: homeService.calendarLink, enabled: !!user });
  const change = useMutation({
    mutationFn: (make: boolean): Promise<CalendarLink | void> => (make ? homeService.newCalendarLink() : homeService.removeCalendarLink()),
    onSuccess: made => queryClient.setQueryData(key, made || null),
    onError: err => handleError(err, 'That did not work. Please try again.'),
  });
  return { ...link, change };
}
