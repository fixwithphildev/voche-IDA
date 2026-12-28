import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { useAuthContext } from '../contexts/AuthContext';
import { directoryService } from '../services/directoryService';
import type { DirectorySearch, DirectoryText } from '../types/directory';
import { useErrorHandler } from './useErrorHandler';

export const DIRECTORY_KEY = ['directory'];

/** Whether trying again could help: not when the server said no. */
const retry = (times: number, error: unknown) => ((error as { status?: number })?.status ?? 500) >= 500 && times < 2;

export function useDirectorySearch(search: DirectorySearch) {
  const { isAuthenticated } = useAuthContext();
  return useQuery({
    queryKey: [...DIRECTORY_KEY, 'search', search],
    queryFn: () => directoryService.search(search),
    placeholderData: keepPreviousData,
    enabled: isAuthenticated,
    retry,
  });
}

export function useDirectoryFilters() {
  const { isAuthenticated } = useAuthContext();
  return useQuery({ queryKey: [...DIRECTORY_KEY, 'filters'], queryFn: directoryService.filters, enabled: isAuthenticated, retry });
}

/** A company account that isn't verified yet can't look in the directory or be in it. */
export function useDirectoryClosed(): boolean {
  const { error } = useDirectoryFilters();
  return (error as { code?: string } | null)?.code === 'COMPANY_NOT_VERIFIED';
}

export function useDirectoryPerson(userId: string | null) {
  return useQuery({
    queryKey: [...DIRECTORY_KEY, 'person', userId],
    queryFn: () => directoryService.person(userId!),
    enabled: !!userId,
    retry,
  });
}

export function useMyDirectoryProfile() {
  const { isAuthenticated } = useAuthContext();
  return useQuery({ queryKey: [...DIRECTORY_KEY, 'me'], queryFn: directoryService.mine, enabled: isAuthenticated, retry });
}

export function useSaveDirectoryProfile() {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: (profile: DirectoryText) => directoryService.save(profile),
    onSuccess: saved => {
      queryClient.setQueryData([...DIRECTORY_KEY, 'me'], saved);
      queryClient.invalidateQueries({ queryKey: DIRECTORY_KEY });
      if (saved.status === 'listed') toast.success('Saved. Other members can find you.');
      else toast.success('Sent to the VOCHE Team', { description: 'You are told as soon as they have read it.' });
    },
    onError: error => handleError(error, 'Your profile could not be saved.'),
  });
}

export function useLeaveDirectory() {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: directoryService.leave,
    onSuccess: () => toast.success('You are no longer in the directory'),
    onError: error => handleError(error, 'That could not be done.'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: DIRECTORY_KEY }),
  });
}
