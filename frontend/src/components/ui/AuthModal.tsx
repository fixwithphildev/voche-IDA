import { ShieldAlert, LogIn, UserPlus } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Button } from "./button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "./dialog";

interface AuthModalProps {
  isOpen: boolean;
  onClose: () => void;
  message?: string;
}

/** Shown when a visitor wants to do something that needs an account. */
export function AuthModal({ isOpen, onClose, message }: AuthModalProps) {
  const navigate = useNavigate();
  const go = (path: string) => {
    onClose();
    navigate(path);
  };

  return (
    <Dialog open={isOpen} onOpenChange={open => !open && onClose()}>
      <DialogContent aria-describedby="auth-message" className="max-w-[calc(100%-2rem)] sm:max-w-md p-6 md:p-8 gap-0 text-center">
        <div className="w-16 h-16 bg-primary-color/10 rounded-full flex items-center justify-center mx-auto mb-6 ring-4 ring-primary-color/5">
          <ShieldAlert className="text-primary-color" size={32} aria-hidden="true" />
        </div>

        <DialogTitle className="text-2xl font-bold mb-2">Please sign in</DialogTitle>
        <DialogDescription id="auth-message" className="mb-8 leading-relaxed max-w-xs mx-auto">
          {message || "You need to be logged in to complete this action. Sign in to your Voche account to continue."}
        </DialogDescription>

        <div className="space-y-3">
          <Button onClick={() => go("/login")} className="w-full cursor-pointer font-bold h-12 rounded-xl gap-2">
            <LogIn size={18} />
            Sign In
          </Button>
          <Button variant="outline" onClick={() => go("/signup")} className="w-full cursor-pointer font-medium h-12 rounded-xl gap-2">
            <UserPlus size={18} />
            Create an Account
          </Button>
        </div>

        <button type="button" onClick={onClose} className="w-full cursor-pointer text-xs text-muted-foreground hover:text-foreground mt-6 font-medium hover:underline">
          Continue Browsing as Guest
        </button>
      </DialogContent>
    </Dialog>
  );
}
