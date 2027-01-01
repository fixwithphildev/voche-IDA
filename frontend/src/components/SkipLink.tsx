import { MAIN_ID } from '../utils/pageTitle';

/** For people who use the keyboard: past the menu in one step. It only shows when they reach it. */
export default function SkipLink() {
  return (
    <a
      href={`#${MAIN_ID}`}
      onClick={e => {
        e.preventDefault();
        document.getElementById(MAIN_ID)?.focus();
      }}
      className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-card focus:px-4 focus:py-3 focus:text-sm focus:font-semibold focus:text-primary focus:shadow-lg"
    >
      Skip to content
    </a>
  );
}
