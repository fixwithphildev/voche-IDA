import { useState } from 'react';
import { Link } from 'react-router-dom';
import { BrandArcs } from '../../components/ui/BrandArcs';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { useAuth } from '../../contexts/AuthContext';
import { Checkbox } from '../../components/ui/checkbox';
import { Eye, EyeOff, Loader2, KeyRound, Mail, ArrowRight } from 'lucide-react';
import { GoogleSignInButton, isGoogleSignInEnabled } from '../../components/auth/GoogleSignInButton';
import { VocheLogo } from '../../components/ui/VocheLogo';
import { WakingUpNote } from '../../components/auth/WakingUpNote';
import { useServerWakeUp } from '../../hooks/useServerWakeUp';

export default function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const { login, loginWithGoogle, isLoading } = useAuth();
  const isWakingUp = useServerWakeUp(isLoading);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await login({ email, password });
    } catch (error: any) {
      console.error('Login error:', error);
    }
  };

  const handleGoogle = async (credential: string) => {
    try {
      await loginWithGoogle(credential);
    } catch (error) {
      console.error('Google sign-in error:', error);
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
            Advancing Health <span className="text-brand-aqua">Equity</span> Together
          </p>
          <p className="text-lg text-slate-300 leading-relaxed">
            Join a global community dedicated to making clinical trials and health resources accessible to everyone, everywhere.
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

      {/* Login Form Section */}
      <div className="flex-1 flex items-center justify-center p-8 bg-background relative">
        <div className="w-full max-w-md space-y-8">
          <div className="lg:hidden absolute top-8 left-8">
            <VocheLogo className="w-36 -ml-1.5" />
          </div>

          <div className="space-y-2 text-center lg:text-left">
            <h1 className="text-3xl font-bold tracking-tight">Welcome back</h1>
            <p className="text-muted-foreground">
              Enter your credentials to access your account
            </p>
          </div>

          <form onSubmit={handleLogin} className="space-y-6">
            <div className="space-y-4">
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
                    required
                  />
                </div>
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <Label htmlFor="password">Password</Label>
                  <Link
                    to="/forgot-password"
                    className="text-sm font-medium text-primary-color hover:text-primary-color/80 transition-colors"
                  >
                    Forgot password?
                  </Link>
                </div>
                <div className="relative">
                  <KeyRound className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                  <Input
                    id="password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="pl-9 pr-10 h-11 bg-muted/30 focus:bg-background transition-all"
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
              </div>
            </div>

            <div className="flex items-center space-x-2">
              <Checkbox id="remember" className="text-primary-color"/>
              <label
                htmlFor="remember"
                className="text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70 text-muted-foreground"
              >
                Remember me for 30 days
              </label>
            </div>

            <Button type="submit" className="w-full h-11 shadow-lg shadow-primary/20 text-base font-semibold cursor-pointer" disabled={isLoading}>
              {isLoading ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Signing in...
                </>
              ) : (
                <>
                  Login<ArrowRight className="ml-2 h-4 w-4" />
                </>
              )}
            </Button>
            <WakingUpNote show={isWakingUp} />
          </form>

          {isGoogleSignInEnabled && (
            <>
              <div className="flex items-center gap-3 text-xs uppercase text-muted-foreground">
                <span className="h-px flex-1 bg-[hsl(var(--border))]" />
                Or continue with
                <span className="h-px flex-1 bg-[hsl(var(--border))]" />
              </div>

              <GoogleSignInButton text="signin_with" onCredential={handleGoogle} disabled={isLoading} />
            </>
          )}

          <div className="text-center text-sm">
            <span className="text-muted-foreground">Don't have an account? </span>
            <Link to="/signup" className="font-semibold text-primary-color hover:text-primary-color/80 transition-colors">
              Sign up for free
            </Link>
          </div>

          <div className="text-center text-sm">
            <span className="text-muted-foreground">Do you work for VOCHE? </span>
            <Link to="/staff/login" className="font-semibold text-primary-color hover:text-primary-color/80 transition-colors">
              Staff login
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}