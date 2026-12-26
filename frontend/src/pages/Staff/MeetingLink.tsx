import { Link } from 'react-router-dom';
import type { ActionItem } from '../../services/staffService';
import { dayText } from './staffRoles';

/** Below an action item: the notes it is from. */
export default function MeetingLink(item: ActionItem) {
  return (
    <p className="text-sm break-words">
      <Link to={`/staff?tab=meetings&meeting=${item.meeting_id}`} className="text-primary hover:underline">{item.meeting_title}, {dayText(item.meeting_on)}</Link>
    </p>
  );
}
