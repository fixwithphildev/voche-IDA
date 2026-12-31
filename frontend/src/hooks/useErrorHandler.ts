import { useAuthContext } from '../contexts/AuthContext';
import { toast } from 'sonner';
import { useCallback } from 'react';

export function useErrorHandler() {
  const { openAuthModal } = useAuthContext();

  const handleError = useCallback((error: any, fallbackMessage: string = 'Please try again later.') => {
    const status = error?.status;
    let message = error?.message || fallbackMessage;

    // Check for nested validation message or list from FastAPI (422)
    if (status === 422 || status === 400) {
      let description = '';
      if (Array.isArray(message)) {
        description = message.map((err: any) => String(err.msg || err.message).replace(/^Value error, /, '')).join(', ');
      } else if (typeof message === 'object' && message !== null) {
        description = message.msg || message.message || JSON.stringify(message);
      } else {
        description = message;
      }
      
      toast.error(status === 422 ? "Please check what you entered" : "That didn't work", {
        description: description || "Something is missing or not filled in correctly.",
      });
      return;
    }

    if (status === 401) {
      // "Token expired", "Invalid token or inactive user"
      openAuthModal(/token/i.test(String(message)) ? "You are no longer signed in. Please sign in again." : message);
      return;
    }

    // The Code of Conduct dialog opens by itself (see apiClient), and says what to do
    if (error?.code === 'conduct_required') return;

    if (status === 403) {
      toast.error("You can't do this", {
        description: message,
      });
      return;
    }

    if (error?.unreachable) {
      toast.error("VOCHE could not be reached", {
        description: "Please check your internet connection and try again.",
      });
      return;
    }

    if (status >= 500) {
      toast.error("Something went wrong", {
        description: "The problem is on our side. Please try again later.",
      });
      return;
    }

    // Fallback error
    toast.error("That didn't work", {
      description: typeof message === 'string' ? message : fallbackMessage,
    });
  }, [openAuthModal]);

  return { handleError };
}

export default useErrorHandler;
