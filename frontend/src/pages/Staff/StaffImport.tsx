import { Link } from 'react-router-dom';
import type { StaffMe } from '../../services/staffService';
import ImportFlow from './ImportFlow';

/** HR brings in the lists they kept before VOCHE. */
export default function StaffImport({ me }: { me: StaffMe }) {
  return (
    <ImportFlow
      names={['people', 'departments', 'agreements', 'deliverables']} bodies={me.bodies}
      title="Import HR's lists" intro="Bring in the lists you kept before VOCHE, one body at a time."
      warning="New people can't sign in until they get a code, and nobody gets an email about this."
      afterwards={(
        <p className="text-sm">
          New people can't sign in yet. When someone is ready to start, make a code for them under{' '}
          <Link to="/staff?tab=people" className="font-medium underline underline-offset-2">People and access</Link> and give it to them.
        </p>
      )}
    />
  );
}
