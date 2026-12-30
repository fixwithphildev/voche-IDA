import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { useAuthContext } from '../contexts/AuthContext';
import { communitySpaceService as service, type CommitteeAddress, type MuteDays, type NewCommittee, type NewGroup, type NewJointSpace, type ReportDecision, type SpaceRole, type SpaceSettings } from '../services/communitySpaceService';
import { useErrorHandler } from './useErrorHandler';
import { MESSAGING_KEY } from './useMessaging';
import { cutToStrip } from '../utils/imageUtils';

// Everything about communities is under 'community', so one invalidation refreshes posts, members and settings together
const KEY = ['community', 'spaces'];

export function useSpaces() {
  const { user } = useAuthContext();
  return useQuery({ queryKey: [...KEY, 'list', user?.id], queryFn: service.list });
}

/** Nothing is asked without a slug: a post in an open forum has no community page. */
export function useSpace(slug: string, invite?: string) {
  const { user } = useAuthContext();
  return useQuery({
    queryKey: [...KEY, slug, user?.id, invite], // what they may see and do depends on who they are
    queryFn: () => service.get(slug, invite),
    enabled: !!slug,
    retry: false,
  });
}

export function useSpaceMembers(slug: string, params: { search?: string; page: number }) {
  return useQuery({ queryKey: [...KEY, slug, 'members', params], queryFn: () => service.members(slug, params), placeholderData: old => old });
}

export function useSpaceRequests(slug: string) {
  return useQuery({ queryKey: [...KEY, slug, 'requests'], queryFn: () => service.requests(slug) });
}

/** Only for the admins of the community. */
export function useClosedCommittees(slug: string) {
  return useQuery({ queryKey: [...KEY, slug, 'closed-committees'], queryFn: () => service.closedCommittees(slug) });
}

/** Only for the admins of the community: which joint spaces it was asked to run too. */
export function useJointInvitations(slug: string) {
  return useQuery({ queryKey: [...KEY, slug, 'joint-invitations'], queryFn: () => service.jointInvitations(slug) });
}

export function useWaitingPosts(slug: string) {
  return useQuery({ queryKey: [...KEY, slug, 'waiting-posts'], queryFn: () => service.waitingPosts(slug) });
}

export function useReportedPosts(slug: string) {
  return useQuery({ queryKey: [...KEY, slug, 'reports'], queryFn: () => service.reports(slug) });
}

/** A change to a community: what it says when it worked, and when it didn't. closes: the community that is gone after it. */
function useSpaceChange<Input, Result = void>(
  change: (input: Input) => Promise<Result>, done: string | ((result: Result, input: Input) => string | null), failed: string,
  closes?: string,
) {
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  return useMutation({
    mutationFn: change,
    onSuccess: (result, input) => {
      const message = typeof done === 'string' ? done : done(result, input);
      if (message) toast.success(message);
    },
    onError: err => handleError(err, failed),
    // Also after a refusal: the page may be showing something that changed
    onSettled: (_, err) => {
      const isGone = (key: readonly unknown[]) => !err && !!closes && key.includes(closes);
      // Asking for a closed one again would show "not found" for a moment, just before its page is left
      queryClient.invalidateQueries({ queryKey: ['community'], predicate: query => isGone(query.queryKey), refetchType: 'none' });
      queryClient.invalidateQueries({ queryKey: MESSAGING_KEY }); // the chat of a working group has the same members
      return queryClient.invalidateQueries({ queryKey: ['community'], predicate: query => !isGone(query.queryKey) });
    },
  });
}

export const useJoinSpace = (slug: string) => useSpaceChange(
  ({ invite, note }: { invite?: string; note?: string }) => service.join(slug, invite, note),
  ({ status }) => (status === 'active' ? 'Welcome! You are in.' : 'Your request is sent. We will tell you what the admins decide.'),
  'Could not join. Please try again.',
);

export const useLeaveSpace = (slug: string) => useSpaceChange(
  (_: 'leave' | 'take back') => service.leave(slug),
  (_, what) => (what === 'leave' ? 'You are no longer a member' : 'You took your request back'),
  'That did not work. Please try again.',
);

export const useChangeRole = (slug: string) => useSpaceChange(
  ({ userId, role, guestUntil = null }: { userId: string; role: SpaceRole; guestUntil?: string | null }) => service.changeRole(slug, userId, role, guestUntil),
  (_, { guestUntil }) => (guestUntil === undefined ? 'Role changed' : guestUntil ? 'Last day saved' : 'They can stay without a last day'),
  'Could not save the change. Please try again.',
);

export const useRemoveMember = (slug: string) => useSpaceChange(
  (userId: string) => service.removeMember(slug, userId), 'Removed', 'Could not remove this person. Please try again.',
);

export const useWarnMember = (slug: string) => useSpaceChange(
  ({ userId, reason }: { userId: string; reason: string }) => service.warnMember(slug, userId, reason),
  'The warning is sent', 'Could not send the warning. Please try again.',
);

export const useMuteMember = (slug: string) => useSpaceChange(
  ({ userId, days, reason }: { userId: string; days: MuteDays; reason: string }) => service.muteMember(slug, userId, days, reason),
  'They are muted now', 'Could not mute this person. Please try again.',
);

export const useEndMute = (slug: string) => useSpaceChange(
  (userId: string) => service.endMute(slug, userId), 'They can write again', 'Could not end the mute. Please try again.',
);

export const useDecideReport = (slug: string) => useSpaceChange(
  ({ itemId, ...decision }: ReportDecision & { itemId: string }) => service.decideReport(slug, itemId, decision),
  (_, { remove }) => (remove ? 'Removed' : 'It stays'), 'Could not save your decision. Please try again.',
);

export const useDecideRequest = (slug: string) => useSpaceChange(
  ({ userId, accept }: { userId: string; accept: boolean }) => service.decideRequest(slug, userId, accept),
  (_, { accept }) => (accept ? 'They are in now' : 'Request declined'), 'Could not save your answer. Please try again.',
);

export const useNewInvite = (slug: string) => useSpaceChange(
  (_: void) => service.newInvite(slug), 'New link ready', 'Could not make a link. Please try again.',
);

export const useStopInvite = (slug: string) => useSpaceChange(
  (_: void) => service.stopInvite(slug), 'The link no longer works', 'Could not stop the link. Please try again.',
);

export const useChangeSettings = (slug: string) => useSpaceChange(
  (settings: SpaceSettings) => service.changeSettings(slug, settings), 'Settings saved', 'Could not save the settings. Please try again.',
);

export const useCreateCommittee = (slug: string) => useSpaceChange(
  (committee: NewCommittee) => service.createCommittee(slug, committee), 'The committee is ready. You are its owner.', 'Could not make the committee. Please try again.',
);

export const useCreateGroup = (slug: string) => useSpaceChange(
  (group: NewGroup) => service.createGroup(slug, group), 'The working group is ready. You are its owner.', 'Could not make the working group. Please try again.',
);

export const useCreateJoint = (slug: string) => useSpaceChange(
  (space: NewJointSpace) => service.createJoint(slug, space),
  (_, { partners }) => `The space is ready. We asked ${partners.length === 1 ? 'the other community' : 'the other communities'}.`,
  'Could not make the space. Please try again.',
);

export const useAnswerJoint = (slug: string) => useSpaceChange(
  ({ space, accept }: { space: string; accept: boolean }) => service.answerJoint(slug, space, accept),
  (_, { accept }) => (accept ? 'Your community helps to run it now' : 'You said no'),
  'Could not save your answer. Please try again.',
);

export const useAskPartner = (space: string) => useSpaceChange(
  (community: string) => service.askPartner(space, community), 'We asked its admins', 'Could not ask this community. Please try again.',
);

export const useRemovePartner = (space: string) => useSpaceChange(
  ({ slug }: { slug: string; leaves: boolean }) => service.removePartner(space, slug),
  (_, { leaves }) => (leaves ? 'Your community no longer runs it' : 'The invitation is taken back'), 'That did not work. Please try again.',
);

/** goAway: leaves its page, which no longer exists. */
export const useCloseSpace = (slug: string, goAway: () => void) => useSpaceChange(
  async (_: void) => { await service.closeCommittee(slug); goAway(); }, 'It is closed', 'Could not close it. Please try again.', slug,
);

export const useReopenCommittee = (slug: string) => useSpaceChange(
  (closed: CommitteeAddress) => service.reopenCommittee(slug, closed.slug), (_, closed) => `${closed.name} is open again`, 'Could not open it again. Please try again.',
);

export const useFinishGroup = (slug: string) => useSpaceChange(
  (outcome: string) => service.finishGroup(slug, outcome), 'The working group is finished. Well done!', 'Could not finish it. Please try again.',
);

export const useResumeGroup = (slug: string) => useSpaceChange(
  (_: void) => service.resumeGroup(slug), 'The working group goes on', 'That did not work. Please try again.',
);

export const useSetPicture = (slug: string, picture: 'logo' | 'banner') => useSpaceChange(
  async (file: File | null) => service.setPicture(slug, picture, file && picture === 'banner' ? await cutToStrip(file) : file),
  (_, file) => `The ${picture} is ${file ? 'saved' : 'removed'}`, `Could not change the ${picture}. Please try again.`,
);

export const useDecidePost = (slug: string) => useSpaceChange(
  ({ itemId, publish, reason }: { itemId: string; publish: boolean; reason?: string }) => service.decidePost(slug, itemId, publish, reason),
  (_, { publish }) => (publish ? 'Published' : 'Not published'), 'Could not save your decision. Please try again.',
);

export const usePinPost = (slug: string) => useSpaceChange(
  ({ postId, pinned }: { postId: string; pinned: boolean }) => service.pinPost(slug, postId, pinned),
  (_, { pinned }) => (pinned ? 'Pinned to the top' : 'No longer pinned'), 'Could not change that. Please try again.',
);
