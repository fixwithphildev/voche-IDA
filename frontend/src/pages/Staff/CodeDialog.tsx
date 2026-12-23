import { useState } from 'react';
import { toast } from 'sonner';
import { Check, Copy } from 'lucide-react';
import { Button } from '../../components/ui/button';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../components/ui/dialog';
import type { StaffPersonWithCode } from '../../services/staffService';
import { formatDate, useDialogClasses } from '../Admin/adminUtils';

/** Shows a new one-time code. We only keep a scrambled copy, so this is the one moment it can be read. */
export default function CodeDialog({ person, onClose }: { person: StaffPersonWithCode; onClose: () => void }) {
  const classes = useDialogClasses();
  const [copied, setCopied] = useState(false);
  const message = [
    `Hi ${person.full_name.split(' ')[0]}, here is your one-time code for the VOCHE staff area: ${person.code}`,
    `1. Open ${window.location.origin}/staff/login and choose "I have a code".`,
    `2. Enter ${person.email} and the code, then choose your own password.`,
    'The code works once. Do not share it.',
  ].join('\n');

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message);
      setCopied(true);
    } catch {
      toast.error('Copying did not work. Write the code down instead.');
    }
  };

  return (
    <Dialog open onOpenChange={open => { if (!open) onClose(); }}>
      {/* A click next to the window must not lose the code */}
      <DialogContent className={`sm:max-w-[440px] border shadow-xl ${classes.content}`} onInteractOutside={e => e.preventDefault()}>
        <DialogHeader>
          <DialogTitle>One-time code for {person.full_name}</DialogTitle>
          <DialogDescription className={classes.muted}>
            Give it to them privately, for example by phone or in a direct message. You can't see it again after you close this.
          </DialogDescription>
        </DialogHeader>
        <p className="rounded-lg border border-[hsl(var(--border))] py-5 text-center text-4xl font-semibold tracking-[0.25em] pl-[0.25em] tabular-nums select-all">
          {person.code}
        </p>
        <p className={`text-sm ${classes.muted}`}>
          They sign in at <strong>/staff/login</strong> with {person.email} and this code, then choose their own password.
          {person.code_expires_at && <> It works once, until {formatDate(person.code_expires_at)}.</>}
        </p>
        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={copy}>{copied ? <Check /> : <Copy />} {copied ? 'Copied' : 'Copy a message for them'}</Button>
          <Button onClick={onClose}>Done</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
