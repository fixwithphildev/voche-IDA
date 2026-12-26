import type { ImportColumn, ImportListName } from '../../services/staffService';

export const LIST_NAMES: Record<ImportListName, { title: string; text: string }> = {
  people: { title: 'People', text: 'Everyone who works for the body, with their contract. Also those who have left.' },
  departments: { title: 'Departments', text: 'Who leads each department, and who its HR contact is.' },
  agreements: { title: 'Agreements', text: 'The goals and learning agreements, signed or not finished yet.' },
  deliverables: { title: 'Deliverables', text: 'What was agreed, and how far it is. Add the agreements list with it.' },
  fundraising: { title: 'Fundraising list', text: 'The calls for proposals, with their stage, deadline and focal point.' },
};

export const MAX_SIZE = 2 * 1000 * 1000;

/** The text of a CSV file. Excel often doesn't write UTF-8, and then names with accents would break. */
export async function textOf(file: File): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  if (bytes[0] === 0x50 && bytes[1] === 0x4b) throw new Error('This is an Excel file. Save it as CSV first, or copy the rows and paste them here.');
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return new TextDecoder('utf-16le').decode(bytes);
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder('windows-1252').decode(bytes);
  }
}

/** A sheet with only the names of the columns. */
export const emptySheet = (columns: ImportColumn[]) => new Blob([`\ufeff${columns.map(c => c.label).join(',')}\r\n`], { type: 'text/csv;charset=utf-8' });
