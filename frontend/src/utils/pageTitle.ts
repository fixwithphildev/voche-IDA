import { useEffect } from 'react';

const SITE = 'VOCHE | Voices of Community for Health Equity';

/** The part of the page after the menu: "Skip to content" and every new page start there. */
export const MAIN_ID = 'main';

export function setPageTitle(title?: string | null) {
  document.title = title ? `${title} | VOCHE` : SITE;
}

/** For a page about one thing: its name in the browser tab, as soon as it is known. */
export function usePageTitle(name?: string | null) {
  useEffect(() => {
    if (name) setPageTitle(name);
  }, [name]);
}
