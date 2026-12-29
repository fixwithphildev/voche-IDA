import { toast } from 'sonner';
import { shrinkPicture } from './imageUtils';

/** Files people attach to an answer or a message. The server checks them again: backend/app/services/attachment_service.py. */
export const MAX_FILES = 3;
const MAX_BYTES = 5 * 1024 * 1024;

const PICTURES = '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp';
export const PDF_AND_PICTURES = `.pdf,application/pdf,${PICTURES}`;
export const WITH_OFFICE = `${PDF_AND_PICTURES},.docx,.xlsx,.pptx`;

const isPicture = (file: File) => /^image\/(jpeg|png|webp)$/.test(file.type);

/** The files already chosen and the new ones, and a message for each one that can't come along.
 * A picture is made smaller first: that is faster to send, and takes out where it was taken. */
export async function withChosen(files: File[], chosen: File[], accept: string): Promise<File[]> {
  const next = [...files];
  for (const file of chosen) {
    if (next.length >= MAX_FILES) {
      toast.error(`Attach at most ${MAX_FILES} files`);
      break;
    }
    // Choosing "all files" in the window, or dropping one, gets around what the button asks for
    if (!accept.split(',').some(type => file.type === type || file.name.toLowerCase().endsWith(type))) {
      toast.error(`${file.name} can't be sent`, {
        description: `You can send PDF, JPG, PNG and WebP files${accept === WITH_OFFICE ? ', and Word, Excel and PowerPoint files (.docx, .xlsx, .pptx)' : ''}.`,
      });
      continue;
    }
    let ready = file;
    if (isPicture(file)) {
      try {
        ready = await shrinkPicture(file);
      } catch (error) {
        toast.error(file.name, { description: (error as Error).message });
        continue;
      }
    }
    if (ready.size > MAX_BYTES) {
      toast.error(`${file.name} is larger than 5 MB`);
      continue;
    }
    next.push(ready);
  }
  return next;
}
