import { useState, type FormEvent, type ReactNode } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Eye, EyeOff, KeyRound, Loader2, Lock } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { staffSession } from '../../lib/staffSession';
import { staffService } from '../../services/staffService';
import { PASSWORD, STAFF_KEY } from './staffRoles';

type Step = 'password' | 'code' | 'choose';

const TEXT: Record<Step, { title: string; intro: string; button: string }> = {
  password: { title: 'Staff login', intro: 'For the people who work for the bodies that run VOCHE.', button: 'Sign in' },
  code: { title: 'Use your one-time code', intro: 'Enter the 6-digit code you got from the IT department or HR.', button: 'Continue' },
  choose: { title: 'Choose your password', intro: 'Your code is right. From now on you sign in with this password.', button: 'Save and sign in' },
};

/** Staff sign in with their address and password. The first time, a one-time code lets them choose that password. */
export default function StaffLogin() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params] = useSearchParams();
  const next = params.get('emails') === '1' ? '/staff?emails=1' : '/staff';  // from the link in an email
  const [step, setStep] = useState<Step>('password');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [again, setAgain] = useState('');
  const [error, setError] = useState('');

  const send = useMutation({
    mutationFn: () => step === 'password' ? staffService.signIn(email, password)
      : step === 'code' ? staffService.checkCode(email, code)
      : staffService.choosePassword(email, code, password),
    onSuccess: () => {
      if (step === 'code') return go('choose');
      queryClient.removeQueries({ queryKey: STAFF_KEY });
      navigate(next, { replace: true });
    },
    onError: (err: { code?: string; message?: unknown }) => {
      // They typed their one-time code as the password, and it is right
      if (step === 'password' && err?.code === 'choose_password') {
        setCode(password);
        return go('choose');
      }
      setError(typeof err?.message === 'string' ? err.message : 'Check what you entered and try again.');
    },
  });

  // Only when the page opens: a login made here goes to /staff by itself
  const [alreadyIn] = useState(() => !!staffSession.get());
  if (alreadyIn) return <Navigate to={next} replace />;

  function go(to: Step) {
    setStep(to);
    setError('');
    setPassword('');
    setAgain('');
    if (to === 'password') setCode('');
  }
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (send.isPending) return;
    if (step === 'choose' && password !== again) return setError('The two passwords are not the same.');
    setError('');
    send.mutate();
  };

  return (
    <div className="container mx-auto p-4 md:p-8 max-w-md min-h-[60vh] flex items-center animate-in fade-in duration-500">
      <Card className="p-6 sm:p-8 w-full">
        <div className="text-center space-y-2 mb-6">
          <div className="mx-auto w-12 h-12 rounded-full bg-primary-color/10 text-primary-color flex items-center justify-center">
            <Lock size={22} aria-hidden />
          </div>
          <h1 className="text-2xl font-semibold">{TEXT[step].title}</h1>
          <p className="text-sm text-muted-foreground">{TEXT[step].intro}</p>
        </div>

        <form onSubmit={submit} className="space-y-4" key={step}>
          {step === 'choose' ? (
            <>
              {/* So the browser saves the new password with the right address */}
              <input type="email" name="username" autoComplete="username" value={email} readOnly hidden />
              <PasswordField id="new-password" label="New password" value={password} onChange={setPassword} isNew autoFocus
                hint={`${PASSWORD.rule} Not something easy like 1234.`} />
              <PasswordField id="new-password-again" label="The same password again" value={again} onChange={setAgain} isNew />
            </>
          ) : (
            <>
              <div className="space-y-2">
                <Label htmlFor="staff-email">Company email address</Label>
                <Input id="staff-email" name="username" type="email" autoComplete="username" required maxLength={255}
                  value={email} onChange={e => setEmail(e.target.value)} />
              </div>
              {step === 'password' ? (
                <PasswordField id="staff-password" label="Password or one-time code" value={password} onChange={setPassword}
                  hint="First time here? Enter the 6-digit code from IT or HR." />
              ) : (
                <div className="space-y-2">
                  <Label htmlFor="staff-code">One-time code</Label>
                  <Input id="staff-code" inputMode="numeric" autoComplete="one-time-code" required maxLength={7} placeholder="6 digits"
                    className="tracking-widest" value={code} onChange={e => setCode(e.target.value.replace(/[^\d ]/g, ''))} />
                </div>
              )}
            </>
          )}

          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}

          <Button type="submit" className="w-full h-11" disabled={send.isPending}>
            {send.isPending && <Loader2 className="animate-spin" />} {TEXT[step].button}
          </Button>
        </form>

        <div className="mt-3 text-center">
          {step === 'password' ? (
            <Button variant="outline" className="w-full h-11" onClick={() => go('code')}><KeyRound /> I have a code</Button>
          ) : (
            <Button variant="link" onClick={() => go('password')}><ArrowLeft /> Back to the staff login</Button>
          )}
        </div>
        <Note>
          {step === 'password' && <>No code, or forgot your password? Ask the IT department or HR.<br /></>}
          Not staff? <Link to="/login" className="text-primary hover:underline">Go to the public login</Link>.
        </Note>
      </Card>
    </div>
  );
}

const Note = ({ children }: { children: ReactNode }) => (
  <p className="mt-4 pt-4 border-t border-[hsl(var(--border))] text-center text-sm text-muted-foreground">{children}</p>
);

function PasswordField({ id, label, value, onChange, hint, isNew, autoFocus }: {
  id: string; label: string; value: string; onChange: (value: string) => void; hint?: string; isNew?: boolean; autoFocus?: boolean;
}) {
  const [shown, setShown] = useState(false);
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <div className="relative">
        <Input id={id} type={shown ? 'text' : 'password'} autoComplete={isNew ? 'new-password' : 'current-password'} required
          minLength={isNew ? PASSWORD.min : undefined} maxLength={PASSWORD.max} autoFocus={autoFocus} className="pr-11"
          value={value} onChange={e => onChange(e.target.value)} aria-describedby={hint && `${id}-hint`} />
        <Button type="button" variant="ghost" size="icon" className="absolute right-0 top-0 h-full w-11 text-muted-foreground"
          onClick={() => setShown(s => !s)} aria-label={shown ? 'Hide what you typed' : 'Show what you typed'}>
          {shown ? <EyeOff size={16} /> : <Eye size={16} />}
        </Button>
      </div>
      {hint && <p id={`${id}-hint`} className="text-sm text-muted-foreground">{hint}</p>}
    </div>
  );
}
