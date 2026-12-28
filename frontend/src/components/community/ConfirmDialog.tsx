import { Loader2 } from 'lucide-react';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';

/** Asks once more before something that is hard to undo. */
export function ConfirmDialog({ title, text, yes, no = 'Cancel', open, pending, onYes, onClose }: {
  title: string; text: string; yes: string; no?: string; open: boolean; pending: boolean; onYes: () => void; onClose: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={next => { if (!next && !pending) onClose(); }}>
      <DialogContent className="sm:max-w-[440px]">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{text}</DialogDescription>
        </DialogHeader>
        <DialogFooter className="gap-2">
          <Button variant="outline" className="cursor-pointer" onClick={onClose} disabled={pending}>{no}</Button>
          <Button variant="destructive" className="cursor-pointer gap-2" onClick={onYes} disabled={pending}>
            {pending && <Loader2 size={16} className="animate-spin" />}{yes}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
