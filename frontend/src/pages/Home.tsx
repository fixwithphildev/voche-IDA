import { MemberHome } from '../components/home/MemberHome';
import { VisitorHome } from '../components/home/VisitorHome';
import { Skeleton } from '../components/ui/skeleton';
import { useAuthContext } from '../contexts/AuthContext';

/** While we ask who is signed in: neither the page for visitors nor an empty one. */
const Skeletons = () => (
  <div className="container mx-auto space-y-8 p-4 md:p-8"><Skeleton className="h-40" /><Skeleton className="h-64" /></div>
);

export default function Home() {
  const { user, isChecking } = useAuthContext();
  if (!user) return isChecking ? <Skeletons /> : <VisitorHome />;
  return <MemberHome user={user} />;
}
