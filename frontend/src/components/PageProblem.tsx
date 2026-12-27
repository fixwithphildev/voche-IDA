import { Component, type ReactNode } from 'react';
import { RefreshCw, WifiOff } from 'lucide-react';
import { Button } from './ui/button';
import { Spinner } from './ui/spinner';

const RELOADED = 'voche_reloaded';

/** The page's own file did not arrive. Every browser words this differently */
const fileIsMissing = (error: Error) => /dynamically imported module|importing a module script|unable to preload/i.test(error.message);

function reloadedJustNow() {
  try {
    return Date.now() - Number(sessionStorage.getItem(RELOADED) || 0) < 60_000;
  } catch {
    return true; // storage unavailable (private mode): never reload without being asked
  }
}

interface Props {
  path: string;
  children: ReactNode;
}

interface State {
  error: Error | null;
  busy: boolean;
}

/**
 * Around every page: when one can't be shown, the menu stays and people can try again.
 * Without this the whole screen would be empty.
 */
export class PageProblem extends Component<Props, State> {
  state: State = { error: null, busy: false };

  static getDerivedStateFromError(error: Error): State {
    return { error, busy: fileIsMissing(error) && !reloadedJustNow() };
  }

  componentDidCatch(error: Error) {
    // Every update of the site gives the page files new names. Someone who still has the old version open
    // then asks for a file that is gone: get the new version, once
    if (fileIsMissing(error) && !reloadedJustNow()) void this.reload();
  }

  componentDidUpdate(before: Props) {
    if (before.path !== this.props.path && this.state.error) this.setState({ error: null, busy: false });
  }

  reload = async () => {
    this.setState({ busy: true });
    try {
      // The browser keeps answers for these files for a year, also "it is gone". Ask again past what it kept
      const file = /https?:\/\/\S+/.exec(this.state.error?.message ?? '')?.[0];
      await fetch(file ?? window.location.origin, { cache: 'reload' });
      sessionStorage.setItem(RELOADED, String(Date.now()));
      window.location.reload();
    } catch {
      this.setState({ busy: false }); // no internet: reloading now would lose the whole site
    }
  };

  render() {
    const { error, busy } = this.state;
    if (!error) return this.props.children;
    if (busy) {
      return (
        <div className="min-h-[80vh] flex items-center justify-center">
          <Spinner size="lg" />
        </div>
      );
    }
    const missing = fileIsMissing(error);
    return (
      <div role="alert" className="min-h-[80vh] flex flex-col items-center justify-center text-center gap-4 p-6">
        {missing && <WifiOff size={40} className="text-muted-foreground" aria-hidden="true" />}
        <h1 className="text-2xl font-bold">{missing ? 'This page could not be loaded' : 'Something went wrong on this page'}</h1>
        <p className="text-muted-foreground max-w-md">
          {missing ? 'Please check your internet connection and try again.' : 'Please try again. If it keeps happening, tell us with the feedback button.'}
        </p>
        <Button onClick={this.reload} className="gap-2 cursor-pointer"><RefreshCw size={16} /> Try again</Button>
      </div>
    );
  }
}
