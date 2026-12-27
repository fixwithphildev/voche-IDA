import { FileText, Gavel, NotebookPen, type LucideIcon } from 'lucide-react';
import type { BoardKind, BoardOutcome } from '../../services/staffService';
import type { Tone } from '../Admin/adminUtils';

export const BOARD_KINDS: Record<BoardKind, { label: string; many: string; icon: LucideIcon; tone: string; day: string; hint: string }> = {
  paper: { label: 'Paper', many: 'Papers', icon: FileText, tone: 'trust-blue', day: 'Day of the meeting', hint: 'Something to read before a meeting, such as a budget or a report.' },
  minutes: { label: 'Minutes', many: 'Minutes', icon: NotebookPen, tone: 'trust-purple', day: 'Day of the meeting', hint: 'What was said and decided in a meeting.' },
  resolution: { label: 'Resolution', many: 'Resolutions', icon: Gavel, tone: 'trust-amber', day: 'Day of the decision', hint: 'One decision of the board, word for word.' },
};
export const ALL_BOARD_KINDS = Object.keys(BOARD_KINDS) as BoardKind[];

export const OUTCOMES: Record<BoardOutcome, { label: string; tone: Tone }> = {
  proposed: { label: 'Proposed', tone: 'amber' }, adopted: { label: 'Adopted', tone: 'green' }, rejected: { label: 'Rejected', tone: 'red' },
};
