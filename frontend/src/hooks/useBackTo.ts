import { useLocation } from 'react-router-dom';

export interface BackTo { path: string; name: string }

/** Where "Back" goes on the page of a post, an event or a resource: the list someone came from (its links pass
 * state={{ back }}), or else the place that it belongs to. The two differ for something shared by another community. */
export function useBackTo(home: BackTo): BackTo {
  const { state } = useLocation() as { state: { back?: BackTo } | null };
  return state?.back ?? home;
}
