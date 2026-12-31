import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { trialService, type TrialFilters } from '../services/trialService';

export function useTrials(filters: TrialFilters = {}, enabled = true) {
  return useQuery({
    queryKey: ['trials', filters], 
    queryFn: () => trialService.getTrials(filters),
    enabled,
    retry: false
  });
}

/** One page of the search, with the number of all trials found. The old page stays until the next one is there. */
export function useTrialPage(filters: TrialFilters) {
  return useQuery({
    queryKey: ['trials', 'page', filters],
    queryFn: () => trialService.getTrialPage(filters),
    placeholderData: keepPreviousData,
    retry: false,
  });
}

export function useTrialOverview() {
  return useQuery({ queryKey: ['trials', 'overview'], queryFn: trialService.getOverview });
}
