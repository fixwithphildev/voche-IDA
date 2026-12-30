import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { resourceService } from '../services/resourceService';
import { useErrorHandler } from './useErrorHandler';

function useResourceAction<Input>(action: (input: Input) => Promise<void>, done: string, failed: string) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: action,
    onSuccess: () => { toast.success(done); },
    onError: err => handleError(err, failed),
    // Also after a refusal: someone else may have been faster
    onSettled: () => ['resources', 'resource'].forEach(key => queryClient.invalidateQueries({ queryKey: [key] })),
  });
}

/** Nobody else sees it any more. */
export const useTakeOut = (id: string) =>
  useResourceAction((reason: string) => resourceService.takeOut(id, reason), 'Resource taken out', 'Could not take it out. Please try again.');

export const usePutBack = () =>
  useResourceAction((id: string) => resourceService.putBack(id), 'The resource is back', 'Could not put it back. Please try again.');

/** What moderators took out: in one community, or of what is for all of VOCHE. */
export const useTakenOut = (communityId: string | undefined, enabled: boolean) =>
  useQuery({ queryKey: ['resources', 'taken-out', communityId], queryFn: () => resourceService.getTakenOut(communityId), enabled });
