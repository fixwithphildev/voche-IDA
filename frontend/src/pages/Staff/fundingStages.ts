import type { FundingCall, FundingStage } from '../../services/staffService';
import type { Tone } from '../Admin/adminUtils';
import { daysLeft } from './staffRoles';

/** In the order a call goes through them. */
export const STAGES: Record<FundingStage, { label: string; tone: Tone; hint: string }> = {
  forthcoming: { label: 'Forthcoming', tone: 'gray', hint: 'The call is not open yet.' },
  available: { label: 'Available', tone: 'gray', hint: 'It is open, and nobody has started on it.' },
  pursuing_coordinator: { label: 'Pursuing coordinator', tone: 'amber', hint: 'We are looking for an organisation that leads the proposal.' },
  coordinator_found: { label: 'Coordinator found', tone: 'blue', hint: 'We know who leads the proposal.' },
  in_consortium: { label: 'In consortium', tone: 'blue', hint: 'We are one of the partners.' },
  writing: { label: 'Writing the proposal', tone: 'blue', hint: 'We are working on the text.' },
  submitted: { label: 'Submitted', tone: 'amber', hint: 'We are waiting for the answer.' },
  awarded: { label: 'Awarded', tone: 'green', hint: 'We got it.' },
  unsuccessful: { label: 'Unsuccessful', tone: 'red', hint: "We didn't get it." },
  no_go: { label: 'No go', tone: 'gray', hint: 'We decided not to go for it.' },
};
export const ALL_STAGES = Object.keys(STAGES) as FundingStage[];
const FINISHED: FundingStage[] = ['awarded', 'unsuccessful', 'no_go'];

/** The parts of the list by deadline. The first one that fits counts. */
export const GROUPS: { id: string; title: string; text?: string; closed?: boolean; has: (c: FundingCall) => boolean }[] = [
  { id: 'finished', title: 'Finished', closed: true, has: c => FINISHED.includes(c.stage) },
  { id: 'submitted', title: 'Submitted', has: c => c.stage === 'submitted' },
  { id: 'passed', title: 'The deadline has passed', text: 'Open the call and choose how it went, such as Submitted or No go.', has: c => c.passed },
  { id: 'next', title: 'Next deadlines', has: c => !!c.next_deadline },
  { id: 'none', title: 'No deadline yet', has: () => true },
];
/** In the order of the page. */
export const SHOWN_GROUPS = ['passed', 'next', 'none', 'submitted', 'finished'].map(id => GROUPS.find(g => g.id === id)!);

/** "In 12 days". Only while it still counts. */
export const deadlineNews = (c: FundingCall) =>
  !c.next_deadline || c.stage === 'submitted' || FINISHED.includes(c.stage) ? null : daysLeft(c.next_deadline);
/** Of two deadlines: which one is next. */
export const whichDeadline = (c: FundingCall) => !c.second_deadline ? '' : c.next_deadline === c.deadline ? 'First stage' : 'Second stage';
