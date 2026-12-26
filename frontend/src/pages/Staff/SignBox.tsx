import { useId, useState, type FormEvent, type ReactNode } from 'react';
import { Loader2 } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';

/** Signing is typing your own name. The server checks it against the staff list. */
export default function SignBox({ title, text, name, button, pending, problems, onSign, children }: {
  title: string; text: ReactNode; name: string; button: string; pending: boolean;
  /** Why it couldn't be signed */
  problems: string[]; onSign: (signature: string) => void; children?: ReactNode;
}) {
  const id = useId();
  const [signature, setSignature] = useState('');
  const submit = (e: FormEvent) => { e.preventDefault(); if (signature.trim() && !pending) onSign(signature); };

  return (
    <Card className="p-5 border-primary-color/40">
      <form onSubmit={submit} className="space-y-4">
        <div className="space-y-1">
          <h3 className="font-semibold">{title}</h3>
          <p className="text-sm text-muted-foreground">{text}</p>
        </div>
        {problems.length > 0 && (
          <div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm">
            {problems.length === 1 ? problems[0] : (
              <ul className="list-disc pl-5 space-y-1">{problems.map(p => <li key={p}>{p}</li>)}</ul>
            )}
          </div>
        )}
        <div className="space-y-2 max-w-md">
          <Label htmlFor={id}>Your full name</Label>
          <Input id={id} value={signature} onChange={e => setSignature(e.target.value)} maxLength={255} autoComplete="off" aria-describedby={`${id}-hint`} />
          <p id={`${id}-hint`} className="text-sm text-muted-foreground">
            This is your signature. Type it as it is on the staff list: <strong className="text-foreground">{name}</strong>
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={!signature.trim() || pending}>{pending && <Loader2 className="animate-spin" />} {button}</Button>
          {children}
        </div>
      </form>
    </Card>
  );
}

/** For onError, instead of the usual pop-up message. */
export const shownOnThePage = () => {};

/** What the server said, for a SignBox. */
export function problemOf(error: unknown): string[] {
  if (!error) return [];
  const { message } = error as { message?: unknown };
  return [typeof message === 'string' ? message : 'This could not be sent. Check your connection and try again.'];
}
