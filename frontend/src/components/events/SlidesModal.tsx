import { useState, type FormEvent, type ReactNode } from 'react';
import { Loader2 } from 'lucide-react';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '../ui/dialog';
import { FilePicker } from '../ui/FilePicker';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { useSetSlides } from '../../hooks/useEvents';
import type { Event } from '../../types/db';
import { fullLinkError } from '../../utils/events';

const MOST_MB = 5; // like the server

const fileError = (file: File) => {
  if (file.type !== 'application/pdf') return 'Save the slides as a PDF first, or add a link to them.';
  return file.size > MOST_MB * 1024 * 1024 ? `A PDF can be at most ${MOST_MB} MB. For bigger slides, add a link.` : null;
};

/** For those who run the event: add its slides, or replace them. */
export function SlidesModal({ event, children }: { event: Event; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [link, setLink] = useState('');
  const [typing, setTyping] = useState(false); // no red text about a link that is only half written
  const save = useSetSlides(event.event_id);
  const changing = !!event.slides;
  const linkError = link.trim() ? fullLinkError(link.trim()) : null;
  const ready = file ? !fileError(file) : !!link.trim() && !linkError;

  const handleOpen = (next: boolean) => {
    if (save.isPending) return;
    if (next) {
      setFile(null);
      setLink(event.slides?.url ?? '');
    }
    setOpen(next);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!ready || save.isPending) return;
    save.mutate(file ? { file } : { link: link.trim() }, { onSuccess: () => setOpen(false) });
  };

  return (
    <Dialog open={open} onOpenChange={handleOpen}>
      <DialogTrigger asChild>{children}</DialogTrigger>
      <DialogContent className="sm:max-w-[480px]">
        <DialogHeader>
          <DialogTitle>{changing ? 'Replace the slides' : 'Add the slides'}</DialogTitle>
          <DialogDescription>
            {changing
              ? 'People see the new slides at once. They replace the old ones.'
              : `${event.community_name ? `The people in ${event.community_name}` : 'Everyone'} can open them. The people who registered get a notification.`}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <FilePicker current={file} accept="application/pdf" hint={`PDF, up to ${MOST_MB} MB`} error={file && fileError(file)} onChoose={setFile} onRemove={() => setFile(null)} />
          {!file && (
            <div className="space-y-2">
              <Label htmlFor="slides-link">Or a link to them</Label>
              <Input
                id="slides-link"
                type="url"
                value={link}
                onChange={e => { setTyping(true); setLink(e.target.value); }}
                onBlur={() => setTyping(false)}
                maxLength={500}
                placeholder="https://..."
                aria-invalid={!typing && !!linkError}
                aria-describedby="slides-link-help"
              />
              <p id="slides-link-help" className={`text-xs ${!typing && linkError ? 'text-destructive' : 'text-muted-foreground'}`}>
                {(!typing && linkError) || 'Check that people can open it without your account.'}
              </p>
            </div>
          )}
          <DialogFooter className="gap-2">
            <Button type="button" variant="outline" className="cursor-pointer" onClick={() => handleOpen(false)}>Cancel</Button>
            <Button type="submit" className="gap-2 cursor-pointer" disabled={!ready || save.isPending}>
              {save.isPending && <Loader2 size={16} className="animate-spin" />} Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
