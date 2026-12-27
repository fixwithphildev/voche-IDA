import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Check, Loader2 } from 'lucide-react';
import { Button } from './ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from './ui/dialog';
import { useAuth } from '../contexts/AuthContext';
import { useErrorHandler } from '../hooks/useErrorHandler';
import { userService } from '../services/userService';
import { CONDUCT_IN_SHORT, CONDUCT_REQUIRED_EVENT, CONDUCT_VERSION } from '../pages/Legal/conduct';

const LATER = 'voche_conduct_later';

/** Asks people who joined before the Code of Conduct, joined with Google, or accepted an older one.
 * They can put it off and read on, but the server then refuses what they want to post or send, and it opens again.
 * quiet: a page where it would be in the way, such as the text itself. */
export default function ConductDialog({ quiet }: { quiet: boolean }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { handleError } = useErrorHandler();
  const [later, setLater] = useState(() => sessionStorage.getItem(LATER));

  useEffect(() => {
    const ask = () => { sessionStorage.removeItem(LATER); setLater(null); };
    window.addEventListener(CONDUCT_REQUIRED_EVENT, ask);
    return () => window.removeEventListener(CONDUCT_REQUIRED_EVENT, ask);
  }, []);

  const accept = useMutation({
    mutationFn: () => userService.acceptConduct(CONDUCT_VERSION),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
      toast.success('Thank you. You can now post and write to other members.');
    },
    onError: (err) => handleError(err, 'Could not save it. Please try again.'),
  });

  const putOff = () => {
    if (!user) return;
    sessionStorage.setItem(LATER, user.id);
    setLater(user.id);
  };

  const open = !!user && user.conduct_accepted === false && later !== user.id && !quiet;
  return (
    <Dialog open={open} onOpenChange={isOpen => { if (!isOpen) putOff(); }}>
      <DialogContent className="sm:max-w-[480px] max-h-[90vh] overflow-y-auto" onInteractOutside={e => e.preventDefault()}>
        <DialogHeader>
          <DialogTitle>Our Code of Conduct</DialogTitle>
          <DialogDescription>Please agree to it before you post or write to other members.</DialogDescription>
        </DialogHeader>
        <ul className="space-y-2.5 text-sm">
          {CONDUCT_IN_SHORT.map(rule => (
            <li key={rule} className="flex gap-2.5">
              <Check size={16} className="text-primary-color shrink-0 mt-0.5" aria-hidden /> {rule}
            </li>
          ))}
        </ul>
        <p className="text-sm">
          <Link to="/code-of-conduct" target="_blank" rel="noreferrer" className="text-primary-color hover:underline">
            Read the whole Code of Conduct
          </Link>
        </p>
        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={putOff} disabled={accept.isPending}>Not now</Button>
          <Button onClick={() => accept.mutate()} disabled={accept.isPending}>
            {accept.isPending && <Loader2 size={16} className="mr-2 animate-spin" />}
            I agree
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
