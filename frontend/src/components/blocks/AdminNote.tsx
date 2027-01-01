import { Link } from 'react-router-dom';
import { EyeOff, Pencil } from 'lucide-react';
import { useAuthContext } from '../../contexts/AuthContext';
import { isAdmin } from '../../utils/userTypes';
import { Button } from '../ui/button';

/** On a topic or guide, only for the VOCHE admins: the way to change it, and whether other people see it. */
export function AdminNote({ hidden, label, to }: {
  /** Why other people don't see it: "This guide is a draft." */
  hidden?: string;
  label: string; to: string;
}) {
  const { user } = useAuthContext();
  if (!isAdmin(user)) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3 text-sm">
      <p className="flex min-w-0 items-center gap-2">
        {hidden && <EyeOff size={16} className="shrink-0 text-primary-color" aria-hidden="true" />}
        {hidden ? `${hidden} Only admins see this page.` : 'You are an admin: you can change this page.'}
      </p>
      <Button asChild size="sm" variant="outline"><Link to={to}><Pencil /> {label}</Link></Button>
    </div>
  );
}
