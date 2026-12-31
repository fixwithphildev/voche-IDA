import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { BrandArcs } from '../../components/ui/BrandArcs';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { useAuth } from '../../contexts/AuthContext';
import { Eye, EyeOff, Loader2, Mail, Lock, User, ArrowRight } from 'lucide-react';
import { toast } from 'sonner';
import { cn } from '../../lib/utils';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../../components/ui/select';
import type { UserType } from '../../types/db';
import { USER_TYPE_OPTIONS } from '../../utils/userTypes';
import { GoogleSignInButton, isGoogleSignInEnabled } from '../../components/auth/GoogleSignInButton';
import { WakingUpNote } from '../../components/auth/WakingUpNote';
import { VocheLogo } from '../../components/ui/VocheLogo';

import { useErrorHandler } from '../../hooks/useErrorHandler';
import { useServerWakeUp } from '../../hooks/useServerWakeUp';
import { CONDUCT_VERSION } from '../Legal/conduct';

const EMAIL = /^\S+@\S+\.\S+$/;

function FieldError({ id, children }: { id: string; children: ReactNode }) {
  return children ? <p id={id} className="text-sm text-destructive">{children}</p> : null;
}

export default function Register() {
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [userType, setUserType] = useState<UserType>('patient');
  const [showPassword, setShowPassword] = useState(false);
  const [consent, setConsent] = useState(false);
  const [hasTried, setHasTried] = useState(false);
  const [takenEmail, setTakenEmail] = useState('');
  const { register, loginWithGoogle, isLoading } = useAuth();
  const { handleError } = useErrorHandler();

  const isWakingUp = useServerWakeUp(isLoading);

  // In the order of the page: the first one that is wrong gets the focus
  const problems = {
    firstName: firstName.trim() ? '' : 'Please enter your first name.',
    lastName: lastName.trim() ? '' : 'Please enter your last name.',
    email: EMAIL.test(email.trim()) ? '' : 'Please enter your full email address, like name@example.com.',
    password: password.length >= 8 ? '' : 'Your password needs at least 8 characters.',
    confirmPassword: confirmPassword && password === confirmPassword ? '' : confirmPassword
      ? 'The two passwords are not the same.' : 'Please type your password again.',
    consent: consent ? '' : 'Please tick this box to agree.',
  };
  type Field = keyof typeof problems;

  const shown: Partial<Record<Field, ReactNode>> = hasTried ? { ...problems } : {};
  if (confirmPassword.length >= password.length && confirmPassword !== '') shown.confirmPassword = problems.confirmPassword;
  if (takenEmail && email.trim() === takenEmail) {
    shown.email = (
      <>
        There is already an account with this email address.{' '}
        <Link to="/login" className="font-semibold underline">Log in instead</Link>
      </>
    );
  }

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setHasTried(true);

    const firstProblem = (Object.keys(problems) as Field[]).find((field) => problems[field]);
    if (firstProblem) {
      document.getElementById(firstProblem)?.focus();
      return;
    }

    try {
      await register({
        email: email.trim(),
        password,
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        user_type: userType,
        conduct_version: CONDUCT_VERSION,
      });
      
      toast.success('Registration successful!');
    } catch (error: any) {
      if (error?.status === 409) {
        setTakenEmail(email.trim());
        document.getElementById('email')?.focus();
        return;
      }
      console.error('Registration error:', error);
      handleError(error, 'Registration failed. Please try again.');
    }
  };

  // The role is chosen in the onboarding wizard right after
  const handleGoogle = async (credential: string) => {
    try {
      await loginWithGoogle(credential);
    } catch (error) {
      console.error('Google sign-up error:', error);
    }
  };

  return (
    <div className="min-h-screen flex animate-in fade-in duration-500">
      {/* Branding Section */}
      <div className="hidden lg:flex lg:w-1/2 relative bg-brand-ink text-white flex-col justify-between p-12 overflow-hidden">
        <BrandArcs className="-right-52 -top-52 h-[34rem] w-[34rem] opacity-30" />

        <div className="z-10 relative">
          <VocheLogo onDark className="w-48 mb-6 -ml-2" />
        </div>

        <div className="z-10 relative max-w-lg mb-20 space-y-6">
          <p className="text-5xl font-bold leading-tight tracking-tight">
            Empowering <span className="text-brand-aqua">Patients</span> & Researchers
          </p>
          <p className="text-lg text-slate-300 leading-relaxed">
            Create an account to access personalized clinical trials, connect with a supportive community, and contribute to medical advancement.
          </p>
        </div>

        <div className="z-10 relative flex justify-between items-center text-sm text-slate-400">
          <p>©{new Date().getFullYear()} Voche Platform. All rights reserved.</p>
          <div className="flex gap-4">
            <Link to="/privacy" className="hover:text-white transition-colors">Privacy</Link>
            <Link to="/terms" className="hover:text-white transition-colors">Terms</Link>
          </div>
        </div>
      </div>

      {/* SignUp Form Section */}
      <div className="flex-1 flex items-center justify-center p-8 bg-background relative overflow-y-auto">
        <div className="w-full max-w-md space-y-8 my-auto">
          <div className="lg:hidden">
            <VocheLogo className="w-36 -ml-1.5" />
          </div>

          <div className="space-y-2 text-center lg:text-left">
            <h1 className="text-3xl font-bold tracking-tight">Create an account</h1>
            <p className="text-muted-foreground">
              Join the VOCHE community today
            </p>
          </div>

          <form onSubmit={handleRegister} className="space-y-5" noValidate>
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor="firstName">First Name</Label>
                  <div className="relative">
                    <User className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                    <Input
                      id="firstName"
                      autoComplete="given-name"
                      placeholder="John"
                      value={firstName}
                      onChange={(e) => setFirstName(e.target.value)}
                      className="pl-9 h-11 bg-muted/30 focus:bg-background transition-all"
                      maxLength={100}
                      aria-invalid={!!shown.firstName}
                      aria-describedby="firstName-error"
                      required
                    />
                  </div>
                  <FieldError id="firstName-error">{shown.firstName}</FieldError>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="lastName">Last Name</Label>
                  <div className="relative">
                    <User className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                    <Input
                      id="lastName"
                      autoComplete="family-name"
                      placeholder="Doe"
                      value={lastName}
                      onChange={(e) => setLastName(e.target.value)}
                      className="pl-9 h-11 bg-muted/30 focus:bg-background transition-all"
                      maxLength={100}
                      aria-invalid={!!shown.lastName}
                      aria-describedby="lastName-error"
                      required
                    />
                  </div>
                  <FieldError id="lastName-error">{shown.lastName}</FieldError>
                </div>
              </div>

              <div className="space-y-2">
                <Label htmlFor="email">Email</Label>
                <div className="relative">
                  <Mail className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                  <Input
                    id="email"
                    type="email"
                    autoComplete="email"
                    placeholder="name@example.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="pl-9 h-11 bg-muted/30 focus:bg-background transition-all"
                    maxLength={255}
                    aria-invalid={!!shown.email}
                    aria-describedby="email-error"
                    required
                  />
                </div>
                <FieldError id="email-error">{shown.email}</FieldError>
              </div>

              <div className="space-y-2">
                <Label htmlFor="role">I am a...</Label>
                <Select onValueChange={(val) => setUserType(val as UserType)} defaultValue={userType}>
                  <SelectTrigger id="role" className="h-11 bg-muted/30 focus:bg-background transition-all">
                    <SelectValue placeholder="Select your role" />
                  </SelectTrigger>
                  <SelectContent>
                    {USER_TYPE_OPTIONS.map(({ value, label }) => (
                      <SelectItem key={value} value={value}>{label}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor="password">Password</Label>
                  <div className="relative">
                    <Lock className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                    <Input
                      id="password"
                      autoComplete="new-password"
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="pl-9 pr-10 h-11 bg-muted/30 focus:bg-background transition-all"
                      aria-invalid={!!shown.password}
                      aria-describedby="password-hint"
                      required
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className="absolute right-0 top-0 h-11 w-11 text-muted-foreground hover:text-foreground cursor-pointer"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    onClick={() => setShowPassword(!showPassword)}
                    >
                      {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                    </Button>
                  </div>
                  <p id="password-hint" className={cn('text-sm', shown.password ? 'text-destructive' : 'text-muted-foreground')}>
                    {shown.password || 'At least 8 characters'}
                  </p>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="confirmPassword">Confirm</Label>
                  <div className="relative">
                    <Lock className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                    <Input
                      id="confirmPassword"
                      autoComplete="new-password"
                      type={showPassword ? 'text' : 'password'}
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      className="pl-9 h-11 bg-muted/30 focus:bg-background transition-all"
                      aria-invalid={!!shown.confirmPassword}
                      aria-describedby="confirmPassword-error"
                      required
                    />
                  </div>
                  <FieldError id="confirmPassword-error">{shown.confirmPassword}</FieldError>
                </div>
              </div>
            </div>

            <div className="space-y-2 pt-2 pb-2">
              <div className="flex items-start space-x-2">
                <input
                  type="checkbox"
                  id="consent"
                  className="mt-1 h-4 w-4 rounded border-gray-300 text-primary-color focus:ring-primary cursor-pointer"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                  aria-invalid={!!shown.consent}
                  aria-describedby="consent-error"
                  required
                />
                <Label htmlFor="consent" className="text-sm font-normal text-muted-foreground leading-snug cursor-pointer">
                  I agree to the <Link to="/terms" target="_blank" rel="noreferrer" className="text-primary-color hover:underline">Terms of Service</Link>, the <Link to="/privacy" target="_blank" rel="noreferrer" className="text-primary-color hover:underline">Privacy Policy</Link> and the <Link to="/code-of-conduct" target="_blank" rel="noreferrer" className="text-primary-color hover:underline">Code of Conduct</Link>, and consent to data processing.
                </Label>
              </div>
              <FieldError id="consent-error">{shown.consent}</FieldError>
            </div>

            <Button type="submit" className="w-full h-11 shadow-lg shadow-primary/20 text-base font-semibold cursor-pointer" disabled={isLoading}>
              {isLoading ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Creating account...
                </>
              ) : (
                <>
                  Create Account <ArrowRight className="ml-2 h-4 w-4" />
                </>
              )}
            </Button>
            <WakingUpNote show={isWakingUp} />
          </form>

          {isGoogleSignInEnabled && (
            <>
              <div className="flex items-center gap-3 text-xs uppercase text-muted-foreground">
                <span className="h-px flex-1 bg-[hsl(var(--border))]" />
                Or sign up with
                <span className="h-px flex-1 bg-[hsl(var(--border))]" />
              </div>

              <GoogleSignInButton text="signup_with" onCredential={handleGoogle} disabled={isLoading} />
            </>
          )}

          <div className="text-center text-sm pt-4">
            <span className="text-muted-foreground">Already have an account? </span>
            <Link to="/login" className="font-semibold text-primary-color hover:text-primary-color/80 transition-colors">
              Log in
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}