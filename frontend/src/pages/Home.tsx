import { MemberHome } from '../components/home/MemberHome';
import { VisitorHome } from '../components/home/VisitorHome';
import { Skeleton } from '../components/ui/skeleton';
import { useAuthContext } from '../contexts/AuthContext';

/** While we ask who is signed in: neither the page for visitors nor an empty one. */
const Skeletons = () => (
  <div className="app-container space-y-8"><Skeleton className="h-40" /><Skeleton className="h-64" /></div>
);

/** The only page that is as wide as the screen: its parts for visitors have a background of their own. */
export default function Home() {
  const { user, isChecking } = useAuthContext();
  if (!user) return isChecking ? <Skeletons /> : <VisitorHome />;
  return <div className="app-container"><MemberHome user={user} /></div>;
}
