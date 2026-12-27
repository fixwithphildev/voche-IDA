import { apiClient } from '../lib/apiClient';
import { STAFF } from '../lib/api';
import { saveFile } from '../lib/saveFile';
import { staffSession } from '../lib/staffSession';

export type BoardPlace = 'no' | 'reads' | 'keeps';
export type StaffRole = 'superadmin' | 'hr' | 'management' | 'admin' | 'lead' | 'editor' | 'viewer';

/** One of the main bodies that run VOCHE together. */
export interface StaffBody {
  org_id: string;
  name: string;
  short_name?: string | null;
  country: string;
  description?: string | null;
  website?: string | null;
  contact_email: string;
  staff_count: number;
  my_role?: StaffRole | null;
  can_edit: boolean;
  checkin_every: CheckinEvery;
}

/** month: on the 1st */
export type CheckinEvery = 'two_weeks' | 'month';

export interface StaffMe {
  email: string;
  full_name?: string | null;
  /** Signed in at /staff/login. Otherwise: a VOCHE admin with their own account */
  staff_login: boolean;
  superadmin: boolean;
  hr: boolean;
  management: boolean;
  can_manage_people: boolean;
  can_make_codes: boolean;
  can_manage_departments: boolean;
  can_set_checkins: boolean;
  sees_all_bodies: boolean;
  /** HR and management: everyone's contract, agreements and tasks, and the dashboard */
  sees_records: boolean;
  /** For me to sign, or to change */
  agreements_waiting: number;
  /** Late, for me to confirm, or a check-in */
  tasks_waiting: number;
  /** There is a checklist I may see, or I may change the steps */
  sees_onboarding: boolean;
  /** My own checklist isn't finished */
  onboarding_open: boolean;
  /** Steps for me to tick */
  onboarding_waiting: number;
  /** Someone leaves whom I may see */
  sees_leaving: boolean;
  /** I leave myself */
  leaving_myself: boolean;
  leaving_waiting: number;
  news_unread: number;
  /** Calls I look after whose deadline has passed, and nobody has said how it went */
  funding_waiting: number;
  /** Projects I lead whose deadline has passed, or without news for a month */
  projects_waiting: number;
  /** no: the board room is closed to me. keeps: I add and change its papers */
  board: BoardPlace;
  board_new: number;
  /** Polls I haven't answered yet */
  polls_waiting: number;
  bodies: StaffBody[];
}

export interface StaffPerson {
  id: string;
  full_name: string;
  role: StaffRole;
  /** None: works across all bodies */
  org_id?: string | null;
  body_name?: string | null;
  is_active: boolean;
  /** Only for superadmins, HR, management and the body's admins, like last_seen_at */
  email?: string | null;
  last_seen_at?: string | null;
  login_state?: LoginState | null;
  board?: BoardPlace | null;
  can_make_code: boolean;
  is_me: boolean;
}

/** ready: has a password. blocked: too many wrong tries, needs a new code. */
export type LoginState = 'no_code' | 'code_waiting' | 'code_expired' | 'ready' | 'blocked';

/** The one-time code is only in this answer. None if they already have a password. */
export interface StaffPersonWithCode extends StaffPerson {
  code?: string | null;
  code_expires_at?: string | null;
}

interface StaffSessionAnswer {
  access_token: string;
  expires_in: number;
}

export interface NewStaffPerson {
  full_name: string;
  email: string;
  role: StaffRole;
  org_id?: string;
  /** The departments they lead */
  leads?: string[];
  board?: BoardPlace;
}

export type ContractType = 'staff' | 'contributor' | 'intern' | 'volunteer' | 'consultant';

export interface StaffContract {
  contract_type?: ContractType | null;
  weekly_hours?: number | null;
  /** YYYY-MM-DD */
  start_date?: string | null;
  end_date?: string | null;
}

interface AboutPerson {
  pronouns?: string | null;
  location?: string | null;
  working_days?: string | null;
  responsibilities?: string | null;
  skills: string[];
  /** LinkedIn or CV */
  profile_link?: string | null;
}

/** Someone in the directory. */
export interface StaffEntry extends AboutPerson {
  id: string;
  full_name: string;
  /** A superadmin, HR or management */
  all_bodies: boolean;
  /** None: works for all bodies and is not in a department */
  org_id?: string | null;
  body_name?: string | null;
  department_id?: string | null;
  department_name?: string | null;
  job_title?: string | null;
  /** Who they report to, or else their department's lead */
  lead_id?: string | null;
  lead_name?: string | null;
  reports_to?: string | null;
  hr_id?: string | null;
  hr_name?: string | null;
  email?: string | null;
  /** Only for the person, their lead, HR and management */
  contract?: StaffContract | null;
  is_me: boolean;
  can_edit_about: boolean;
  can_edit_place: boolean;
  can_edit_contract: boolean;
}

export type StaffDetails = Partial<AboutPerson & StaffContract & Pick<StaffEntry, 'job_title' | 'department_id' | 'reports_to'>>;

export interface StaffDepartment {
  id: string;
  name: string;
  org_id: string;
  body_name: string;
  lead_id?: string | null;
  lead_name?: string | null;
  hr_id?: string | null;
  hr_name?: string | null;
  people_count: number;
}

export type DepartmentValues = Pick<StaffDepartment, 'name' | 'lead_id' | 'hr_id'>;

export type AgreementStatus = 'not_started' | 'draft' | 'waiting_for_lead' | 'changes_requested' | 'waiting_for_hr' | 'approved';
export type LearningType = 'on_the_job' | 'training';

export interface AgreementText {
  summary?: string | null;
  deliverables: { what: string; done_when: string; /** YYYY-MM-DD */ target_date?: string | null }[];
  learning_goals: { goal: string; type?: LearningType | null }[];
}

/** One for each agreement I may see, and one for everyone who has none yet. */
export interface AgreementRow {
  /** None: not started */
  id?: string | null;
  status: AgreementStatus;
  staff_id: string;
  full_name: string;
  body_name?: string | null;
  department_name?: string | null;
  job_title?: string | null;
  /** Who signs now. Who did sign is in lead_signature and hr_signature */
  lead_name?: string | null;
  hr_name?: string | null;
  lead_signature?: string | null;
  hr_signature?: string | null;
  person_signed_at?: string | null;
  hr_signed_at?: string | null;
  is_mine: boolean;
  is_lead: boolean;
  /** It waits for me */
  my_turn: boolean;
  can_open: boolean;
}

export interface Agreement extends AgreementRow, AgreementText {
  id: string;
  contract_type?: ContractType | null;
  start_date?: string | null;
  /** Sent back when I sign, so that I never sign a newer text than the one I read */
  round: number;
  person_signature?: string | null;
  lead_signed_at?: string | null;
  changes_text?: string | null;
  changes_by?: string | null;
  changes_at?: string | null;
  /** What I can do now: write it, or sign it as the lead or HR */
  step?: 'person' | 'lead' | 'hr' | null;
  /** The name I type to sign */
  sign_as?: string | null;
  /** What I still have to write before I can sign */
  missing: string[];
  /** It comes from HR's list. If it is approved, it was signed before VOCHE and has no PDF here */
  imported_at?: string | null;
  /** Where the signed PDF is then */
  old_link?: string | null;
}

/** done: says the person. confirmed: by their lead or HR. */
export type TaskStatus = 'not_started' | 'in_progress' | 'blocked' | 'done' | 'confirmed';
/** What the person can say themselves. */
export type TaskProgress = Exclude<TaskStatus, 'confirmed'>;

export interface StaffTask {
  id: string;
  staff_id: string;
  full_name: string;
  body_name?: string | null;
  department_name?: string | null;
  lead_name?: string | null;
  hr_name?: string | null;
  /** deliverable: from their agreement. assigned: by their lead or HR. own: by themselves. meeting: an action item. project: of a project */
  kind: 'deliverable' | 'assigned' | 'own' | 'meeting' | 'project';
  title: string;
  /** For a deliverable: how you know it is done */
  details?: string | null;
  due_date: string;
  status: TaskStatus;
  /** With the person's team */
  shared: boolean;
  assigned_by_name?: string | null;
  /** An action item: the notes it is from. None once they are removed */
  meeting_id?: string | null;
  meeting_title?: string | null;
  meeting_on?: string | null;
  /** None once the project is removed */
  project_id?: string | null;
  project_title?: string | null;
  done_at?: string | null;
  confirmed_at?: string | null;
  confirmed_by_name?: string | null;
  comments: number;
  overdue: boolean;
  /** Confirmed, or done if nobody has to confirm it */
  finished: boolean;
  is_mine: boolean;
  is_lead: boolean;
  /** It waits for me to confirm */
  my_turn: boolean;
  can_update: boolean;
  can_confirm: boolean;
  can_reopen: boolean;
  can_edit: boolean;
}

export interface StaffTaskWithNotes extends StaffTask {
  notes: { id: string; author_name?: string | null; status?: TaskStatus | null; text?: string | null; created_at: string }[];
}

/** Me, someone I lead, or anyone for HR and management. */
export interface TaskPerson {
  staff_id: string;
  full_name: string;
  body_name?: string | null;
  department_name?: string | null;
  job_title?: string | null;
  lead_name?: string | null;
  is_mine: boolean;
  is_lead: boolean;
  checkin_every: CheckinEvery;
  last_checkin_at?: string | null;
  /** None: no open tasks */
  next_checkin_on?: string | null;
  checkin_due: boolean;
}

export interface StaffTasksAnswer {
  tasks: StaffTask[];
  people: TaskPerson[];
}

/** Who ticks a step. The last three: VOCHE, once they have a password, filled in their details, or have an approved agreement. */
export type StepTickedBy = 'person' | 'lead' | 'hr' | 'signed_in' | 'details' | 'agreement';
/** late: a step is past its date */
export type OnboardingStatus = 'in_progress' | 'late' | 'finished';

/** What everyone who starts goes through, or only those of one body, department or role. */
export interface OnboardingStep {
  id: string;
  title: string;
  details?: string | null;
  link?: string | null;
  /** Due this many days after the start date */
  days: number;
  org_id?: string | null;
  body_name?: string | null;
  department_id?: string | null;
  department_name?: string | null;
  role?: StaffRole | null;
  ticked_by: StepTickedBy;
}

export type StepValues = Omit<OnboardingStep, 'id' | 'body_name' | 'department_name'>;

export interface ChecklistStep extends Pick<OnboardingStep, 'id' | 'title' | 'details' | 'link' | 'ticked_by'> {
  due_date: string;
  overdue: boolean;
  done_at?: string | null;
  /** None: VOCHE itself */
  done_by_name?: string | null;
  can_tick: boolean;
  can_untick: boolean;
  my_turn: boolean;
}

export interface Checklist {
  staff_id: string;
  full_name: string;
  body_name?: string | null;
  department_name?: string | null;
  job_title?: string | null;
  lead_name?: string | null;
  is_mine: boolean;
  is_lead: boolean;
  status: OnboardingStatus;
  /** The steps count from here */
  starts_on: string;
  finished_at?: string | null;
  /** In the order in which they are due */
  steps: ChecklistStep[];
}

export interface Checklists {
  people: Checklist[];
  /** Only for HR, who can start one */
  without: Pick<Checklist, 'staff_id' | 'full_name' | 'body_name'>[];
}

export type LeavingReason = 'contract_ended' | 'new_job' | 'studies' | 'time' | 'work' | 'personal' | 'other';

export interface LeavingStep extends Pick<ChecklistStep, 'title' | 'details' | 'due_date' | 'overdue' | 'done_at' | 'done_by_name' | 'can_tick' | 'can_untick' | 'my_turn'> {
  key: 'handover' | 'files' | 'handover_checked' | 'successor' | 'survey' | 'certificate' | 'access' | 'slack' | 'drive';
  /** voche: by itself */
  by: 'person' | 'lead' | 'hr' | 'it' | 'voche';
}

export interface LeavingSurvey {
  reason: LeavingReason;
  /** 1 to 5, and 5 is very good */
  rating: number;
  went_well?: string | null;
  could_be_better?: string | null;
}

export interface AlumniChoice {
  show_as_alumni: boolean;
  /** An email address or a link */
  contact?: string | null;
}

/** Someone who leaves in the next 30 days, or has left. The IT department only gets those who have left, with its own steps. */
export interface LeavingPerson extends Partial<AlumniChoice> {
  staff_id: string;
  full_name: string;
  email?: string | null;
  body_name?: string | null;
  department_name?: string | null;
  job_title?: string | null;
  last_day: string;
  /** Their access is off */
  has_left: boolean;
  is_mine: boolean;
  is_lead: boolean;
  status: OnboardingStatus;
  steps: LeavingStep[];
  can_set_last_day: boolean;
  can_make_certificate: boolean;
  lead_name?: string | null;
  contract_type?: ContractType | null;
  start_date?: string | null;
  handover?: string | null;
  handover_at?: string | null;
  open_tasks: Pick<StaffTask, 'id' | 'kind' | 'title' | 'due_date' | 'status'>[];
  /** Confirmed deliverables, for the certificate */
  delivered: string[];
  /** One that I may open */
  has_certificate: boolean;
  certificate_at?: string | null;
  certificate_by_name?: string | null;
  /** Only for the person and HR, like show_as_alumni and contact */
  survey?: LeavingSurvey | null;
}

export interface LeavingList {
  people: LeavingPerson[];
  /** Only for HR, who can say that one of them leaves */
  others: (Pick<LeavingPerson, 'staff_id' | 'full_name' | 'body_name'> & { last_day?: string | null; is_active: boolean })[];
}

/** Someone who has left. HR and management also see those who didn't agree to be found. */
/** Who reads a post: everyone, one body, or one department of it. */
export interface NewsAudience {
  org_id?: string | null;
  body_name?: string | null;
  department_id?: string | null;
  department_name?: string | null;
}

export interface NewsPost extends NewsAudience {
  id: string;
  /** For a new colleague, posted by VOCHE itself */
  welcome: boolean;
  title: string;
  text: string;
  link?: string | null;
  pinned: boolean;
  /** None: VOCHE itself, or the IT department */
  author_name?: string | null;
  author_title?: string | null;
  created_at: string;
  edited_at?: string | null;
  /** Since I last opened the news */
  is_new: boolean;
  can_edit: boolean;
  can_pin: boolean;
  can_remove: boolean;
}

export interface News {
  posts: NewsPost[];
  /** For whom I can post */
  audiences: NewsAudience[];
  as_of: string;
}

/** An empty text on a welcome post: VOCHE writes it. */
export type NewsValues = { title: string; text: string; link: string; pinned: boolean };

export type CalendarKind = 'meeting' | 'deadline' | 'event' | 'day_off' | 'away';
export type CalendarRepeats = 'week' | 'two_weeks' | 'month';
/** What a kind doesn't have is left out by the server, such as the title when someone is away. */
export interface CalendarValues {
  title: string;
  text: string;
  link: string;
  /** The first one, if it repeats */
  starts_on: string;
  ends_on: string | null;
  /** These three: only a meeting */
  start_time: string | null;
  end_time: string | null;
  time_zone: string | null;
  repeats: CalendarRepeats | null;
  repeats_until: string | null;
}
/** Of what repeats there is one for each time, all with the same id. */
export interface CalendarEntry extends NewsAudience {
  id: string;
  /** A task comes from the tasks: mine, or of someone I lead. Funding: the deadline of a call I look after. Project: of one I work on */
  kind: CalendarKind | 'task' | 'funding' | 'project';
  /** A meeting: where it was planned. Where I am it can be another day */
  day: string;
  last_day: string;
  starts_at?: string | null;
  ends_at?: string | null;
  title?: string | null;
  text?: string | null;
  link?: string | null;
  /** Who is away, or whose task it is */
  person_name?: string | null;
  is_mine: boolean;
  /** The bodies that see it. Empty: all of them */
  org_ids: string[];
  author_name?: string | null;
  can_edit: boolean;
  starts_on: string;
  start_time?: string | null;
  end_time?: string | null;
  time_zone?: string | null;
  repeats?: CalendarRepeats | null;
  repeats_until?: string | null;
  /** A meeting: its notes of this day, or whether I can start them */
  notes_id?: string | null;
  can_write_notes: boolean;
}
export interface Calendar {
  entries: CalendarEntry[];
  /** For whom I can add something */
  audiences: NewsAudience[];
  can_be_away: boolean;
}

export type LinkKind = 'policy' | 'course' | 'report' | 'template' | 'drive' | 'slack' | 'other';
/** Only the handbook and the policies have a version and a date. */
export type LinkValues = { title: string; text: string; link: string; version: string; dated: string | null };
export interface StaffLink extends NewsAudience {
  id: string;
  kind: LinkKind;
  title: string;
  text?: string | null;
  link: string;
  version?: string | null;
  dated?: string | null;
  can_edit: boolean;
}
export interface StaffLinkList {
  links: StaffLink[];
  /** For whom I can add a link */
  audiences: NewsAudience[];
  can_add_policies: boolean;
}

/** The board room: only for the members of the board. */
export type BoardKind = 'paper' | 'minutes' | 'resolution';
export type BoardOutcome = 'proposed' | 'adopted' | 'rejected';
export type BoardValues = { title: string; dated: string; text: string; link: string; outcome: BoardOutcome | null };
export interface BoardItem {
  id: string;
  kind: BoardKind;
  title: string;
  /** Of the meeting, or of the decision */
  dated: string;
  text?: string | null;
  link?: string | null;
  outcome?: BoardOutcome | null;
  /** None: someone who is gone */
  author_name?: string | null;
  created_at: string;
  edited_at?: string | null;
  is_new: boolean;
}
export interface BoardRoom {
  items: BoardItem[];
  members: { staff_id: string; full_name: string; keeps: boolean; is_me: boolean }[];
  can_edit: boolean;
  as_of: string;
}

export type QuestionKind = 'choice' | 'rating' | 'text';
export interface PollQuestion { kind: QuestionKind; question: string; choices: string[] }
export interface PollValues { title: string; text: string; anonymous: boolean; closes_on: string; questions: PollQuestion[] }
export interface Poll extends NewsAudience, PollValues {
  id: string;
  closed: boolean;
  author_name?: string | null;
  created_at: string;
  /** By me */
  answered: boolean;
  my_turn: boolean;
  /** These two: only for HR and management */
  people_asked?: number | null;
  people_answered?: number | null;
}
export interface PollList {
  polls: Poll[];
  can_make: boolean;
  /** Whom I can ask */
  audiences: NewsAudience[];
}
/** The number of the choice (0 is the first), 1 to 5, or a text. */
export type PollAnswer = number | string | null;
export interface PollResults {
  poll: Poll;
  /** An anonymous poll that is still open, or with too few answers */
  hidden?: 'open' | 'few' | null;
  questions: (PollQuestion & {
    answered: number;
    /** For each choice, or for 1 to 5. The names are empty in an anonymous poll */
    counts: { count: number; names: string[] }[];
    average?: number | null;
    texts: { text: string; full_name?: string | null }[];
  })[];
}

export interface LearningRecord {
  id: string;
  /** It was a learning goal of an agreement */
  goal?: number | null;
  course_id?: string | null;
  title: string;
  finished_on: string;
  text?: string | null;
  link?: string | null;
}
export interface LearningGoal { goal: string; type: LearningType | null; agreement_id: string; number: number; finished_on?: string | null }
export interface Learner {
  staff_id: string;
  full_name: string;
  body_name?: string | null;
  department_name?: string | null;
  is_mine: boolean;
  goals: LearningGoal[];
  records: LearningRecord[];
}
export interface Learning {
  /** Me first, then my people, or everyone for HR and management */
  people: Learner[];
  courses: StaffLink[];
  can_record: boolean;
}
/** Only a training of my own has a title. */
export type LearningValues = { title: string; finished_on: string; text: string; link: string };
export type LearningAbout = { agreement_id?: string; goal?: number; course_id?: string };

export type FundingStage =
  | 'forthcoming' | 'available' | 'pursuing_coordinator' | 'coordinator_found' | 'in_consortium' | 'writing' | 'submitted' | 'awarded' | 'unsuccessful' | 'no_go';
export interface FundingPerson { staff_id: string; full_name: string }
/** Someone who can look after a call of this body */
export interface FundingChoice extends FundingPerson { org_id: string; is_me: boolean }
type FundingText = 'call_ref' | 'budget' | 'coordinator' | 'partners' | 'work_packages' | 'link' | 'proposal_link' | 'notes';
export type FundingValues = { funder: string; title: string; deadline: string | null; second_deadline: string | null; people: string[] } & Record<FundingText, string>;
/** A call for proposals */
export interface FundingCall extends Partial<Record<FundingText, string | null>> {
  id: string;
  org_id: string;
  body_name: string;
  stage: FundingStage;
  funder: string;
  title: string;
  deadline?: string | null;
  /** Only when there is a first stage */
  second_deadline?: string | null;
  /** The first one that is still to come, or else the last */
  next_deadline?: string | null;
  /** It isn't submitted, and there is no deadline left */
  passed: boolean;
  /** The focal points */
  people: FundingPerson[];
  author_name?: string | null;
  created_at: string;
  edited_at?: string | null;
  /** I am a focal point */
  is_mine: boolean;
  can_edit: boolean;
}
export interface FundingList {
  /** The next deadline first */
  calls: FundingCall[];
  people: FundingChoice[];
  /** The bodies whose old list I can bring in */
  can_import: string[];
}

/** What someone has to do for a project, or after a meeting. The id is the one of the task */
export interface WorkItem {
  id: string;
  staff_id: string;
  full_name: string;
  has_left: boolean;
  title: string;
  due_date: string;
  status: TaskStatus;
  done_at?: string | null;
  overdue: boolean;
  is_mine: boolean;
  /** The task, with what was written about it */
  can_open: boolean;
}
export type WorkItemValues = Pick<WorkItem, 'title' | 'due_date'>;
export interface ActionItem extends WorkItem {
  meeting_id: string;
  meeting_title: string;
  meeting_on: string;
}
export interface MeetingPerson { staff_id: string; full_name: string }
/** Someone who can be there and get action items */
export interface MeetingReader extends MeetingPerson {
  is_me: boolean;
  /** Not only reads the notes, like HR */
  works_there: boolean;
}

type MeetingText = 'link' | 'agenda' | 'minutes' | 'decisions' | 'guests';
export type MeetingValues = { title: string; held_on: string; people: string[] } & Record<MeetingText, string>;
/** The notes of one meeting */
export interface Meeting extends NewsAudience, Partial<Record<MeetingText, string | null>> {
  id: string;
  /** None: it is not on the calendar */
  calendar_id?: string | null;
  title: string;
  held_on: string;
  people: MeetingPerson[];
  items: ActionItem[];
  /** Still open from the days before of the same meeting */
  earlier_items: ActionItem[];
  /** Send it back with a change, so that nobody overwrites someone else */
  version: number;
  author_name?: string | null;
  created_at: string;
  edited_by_name?: string | null;
  edited_at?: string | null;
  can_edit: boolean;
}
export interface MeetingRow extends NewsAudience, Pick<Meeting, 'id' | 'title' | 'held_on' | 'author_name'> {
  /** More than an agenda */
  has_minutes: boolean;
  open_items: number;
}
export interface Meetings {
  /** The newest first */
  meetings: MeetingRow[];
  /** There are older ones */
  more: boolean;
  /** Still open, of all meetings */
  items: ActionItem[];
  /** For whom I can write notes */
  places: NewsAudience[];
}

export type ProjectStage = 'planned' | 'running' | 'on_hold' | 'finished' | 'stopped';
export type ProjectHealth = 'green' | 'amber' | 'red';
export interface ProjectPerson { staff_id: string; full_name: string; leads: boolean; is_me: boolean }
export interface ProjectUpdate {
  id: string;
  author_name?: string | null;
  /** Without these two, something else changed, such as the deadline */
  stage?: ProjectStage | null;
  health?: ProjectHealth | null;
  text?: string | null;
  created_at: string;
}
export interface ProjectRow extends NewsAudience {
  id: string;
  title: string;
  details?: string | null;
  deadline?: string | null;
  link?: string | null;
  stage: ProjectStage;
  health: ProjectHealth;
  /** The leads first */
  people: ProjectPerson[];
  tasks: number;
  tasks_done: number;
  /** What the last update said */
  update_text?: string | null;
  updated_by_name?: string | null;
  /** Without updates: when it was started here */
  updated_at: string;
  author_name?: string | null;
  created_at: string;
  edited_at?: string | null;
  /** The deadline, and it isn't finished */
  passed: boolean;
  /** It is running, and nobody has said how for a month */
  quiet: boolean;
  /** For me, because I lead it */
  waiting: boolean;
  /** I work on it */
  is_mine: boolean;
  is_lead: boolean;
  /** Also give tasks, and say how it is going */
  can_edit: boolean;
  can_remove: boolean;
}
export interface Project extends ProjectRow {
  /** The newest first */
  updates: ProjectUpdate[];
  items: WorkItem[];
}
export interface ProjectList {
  /** By deadline */
  projects: ProjectRow[];
  /** For whom I can start one */
  places: Pick<NewsAudience, 'org_id' | 'body_name'>[];
}
export interface ProjectValues {
  title: string; details: string; department_id: string | null; deadline: string | null; link: string;
  leads: string[];
  /** The others who work on it */
  team: string[];
}
export interface ProjectUpdateValues { stage: ProjectStage; health: ProjectHealth; text: string }

export interface Alumnus extends AlumniChoice, Pick<LeavingPerson, 'staff_id' | 'full_name' | 'job_title' | 'body_name' | 'department_name'> {
  left_on: string;
}

/** Someone on the dashboard. Each task is counted once, and what people wrote for themselves isn't. */
export interface DashboardPerson {
  staff_id: string;
  full_name: string;
  email?: string | null;
  job_title?: string | null;
  org_id?: string | null;
  body_name?: string | null;
  department_id?: string | null;
  department_name?: string | null;
  lead_name?: string | null;
  hr_name?: string | null;
  on_track: number;
  blocked: number;
  /** Also what is blocked and late */
  late: number;
  to_confirm: number;
  confirmed: number;
  /** None: management, who don't need one */
  agreement_status?: AgreementStatus | null;
  /** Nothing has happened since then */
  agreement_since?: string | null;
  agreement_stuck: boolean;
  /** None: they have no checklist */
  onboarding_status?: OnboardingStatus | null;
  onboarding_done: number;
  onboarding_steps: number;
  /** The first step that is still open */
  onboarding_next?: string | null;
  /** None: they don't leave in the next 30 days */
  leaving_status?: OnboardingStatus | null;
  leaving_done: number;
  leaving_steps: number;
  leaving_next?: string | null;
  contract_type?: ContractType | null;
  start_date?: string | null;
  end_date?: string | null;
  /** soon: in the next 30 days. new: in the last 30 days */
  joining?: 'soon' | 'new' | null;
  last_checkin_at?: string | null;
  next_checkin_on?: string | null;
  checkin_due: boolean;
}

/** Who left in the last 30 days. */
export type Leaver = Pick<DashboardPerson, 'staff_id' | 'full_name' | 'job_title' | 'org_id' | 'body_name' | 'department_name'
  | 'leaving_status' | 'leaving_done' | 'leaving_steps' | 'leaving_next'> & { left_on: string };

export interface Dashboard {
  people: DashboardPerson[];
  left: Leaver[];
}

export type TaskValues = Pick<StaffTask, 'title' | 'due_date' | 'shared'> & { details: string };
export interface TaskUpdate { status: TaskProgress; text: string }

export type BodyDetails = Pick<StaffBody, 'description' | 'website' | 'contact_email' | 'country'>;

/** lists: agreements, onboarding and leaving */
export type EmailTopic = 'tasks' | 'lists' | 'calendar' | 'news';
export interface EmailChoice { how_often: 'daily' | 'weekly' | 'never'; topics: EmailTopic[] }
export interface StaffEmails {
  /** None without a staff login: then there is no morning email */
  how_often?: EmailChoice['how_often'] | null;
  topics: EmailTopic[];
  /** VOCHE can write to me */
  sending: boolean;
  /** Only for the IT department */
  why_not?: string | null;
}

/** The lists HR kept before VOCHE. */
export type ImportListName = 'people' | 'departments' | 'agreements' | 'deliverables' | 'fundraising';
export interface ImportColumn { label: string; needed: boolean; hint?: string | null }
export interface ImportListKind { key: ImportListName; columns: ImportColumn[] }
export interface ImportRow {
  /** As in the sheet */
  line: number;
  label: string;
  about: string;
  /** changed: something that was empty is filled in */
  result: 'new' | 'changed' | 'same' | 'left_out';
  notes: string[];
}
export interface ImportedList extends Record<ImportRow['result'], number> {
  key: ImportListName;
  /** Why none of it can be read */
  problem?: string | null;
  /** read_as is empty for a column VOCHE doesn't know */
  columns: { name: string; read_as?: string | null }[];
  rows: ImportRow[];
}
export interface ImportOutcome {
  saved: boolean;
  /** Sent back when I import, so that what I saw is what is saved */
  fingerprint: string;
  lists: ImportedList[];
}
/** The server goes through every row, and may have to wake up first. */
const TAKES_LONGER = { timeout: 120_000 };

const start = ({ access_token, expires_in }: StaffSessionAnswer) => staffSession.save(access_token, expires_in);

export const staffService = {
  signIn: async (email: string, password: string) =>
    start((await apiClient.post<StaffSessionAnswer>(STAFF.LOGIN, { email, password })).data),
  checkCode: async (email: string, code: string): Promise<void> => { await apiClient.post(STAFF.CHECK_CODE, { email, code }); },
  choosePassword: async (email: string, code: string, password: string) =>
    start((await apiClient.post<StaffSessionAnswer>(STAFF.CHOOSE_PASSWORD, { email, code, password })).data),
  signOut: async () => {
    try {
      await apiClient.post(STAFF.LOGOUT);
    } finally {
      staffSession.clear();
    }
  },
  me: async (): Promise<StaffMe> => (await apiClient.get(STAFF.ME)).data,
  people: async (): Promise<StaffPerson[]> => (await apiClient.get(STAFF.PEOPLE)).data,
  newCode: async (id: string): Promise<StaffPersonWithCode> => (await apiClient.post(STAFF.NEW_CODE(id))).data,
  addPerson: async (person: NewStaffPerson): Promise<StaffPersonWithCode> => (await apiClient.post(STAFF.PEOPLE, person)).data,
  updatePerson: async (id: string, changes: Partial<Pick<StaffPerson, 'full_name' | 'role' | 'is_active'> & Pick<NewStaffPerson, 'leads' | 'board'>>): Promise<StaffPerson> =>
    (await apiClient.patch(STAFF.PERSON(id), changes)).data,
  updateBody: async (orgId: string, changes: Partial<BodyDetails>): Promise<StaffBody> =>
    (await apiClient.patch(STAFF.BODY(orgId), changes)).data,
  directory: async (): Promise<StaffEntry[]> => (await apiClient.get(STAFF.DIRECTORY)).data,
  updateDetails: async (id: string, details: StaffDetails): Promise<StaffEntry> =>
    (await apiClient.patch(STAFF.DETAILS(id), details)).data,
  departments: async (): Promise<StaffDepartment[]> => (await apiClient.get(STAFF.DEPARTMENTS)).data,
  addDepartment: async (values: DepartmentValues & { org_id: string }): Promise<StaffDepartment> =>
    (await apiClient.post(STAFF.DEPARTMENTS, values)).data,
  updateDepartment: async (id: string, values: DepartmentValues): Promise<StaffDepartment> =>
    (await apiClient.patch(STAFF.DEPARTMENT(id), values)).data,
  removeDepartment: async (id: string): Promise<void> => { await apiClient.delete(STAFF.DEPARTMENT(id)); },
  meetings: async (search: string): Promise<Meetings> => (await apiClient.get(STAFF.MEETINGS, { params: search ? { search } : {} })).data,
  meeting: async (id: string): Promise<Meeting> => (await apiClient.get(STAFF.MEETING(id))).data,
  meetingPeople: async (place: NewsAudience): Promise<MeetingReader[]> =>
    (await apiClient.get(STAFF.MEETING_PEOPLE, { params: { org_id: place.org_id ?? undefined, department_id: place.department_id ?? undefined } })).data,
  addMeeting: async (values: MeetingValues & Pick<NewsAudience, 'org_id' | 'department_id'> & { calendar_id: string | null }): Promise<Meeting> =>
    (await apiClient.post(STAFF.MEETINGS, values)).data,
  editMeeting: async (id: string, values: MeetingValues & { version: number }): Promise<Meeting> => (await apiClient.put(STAFF.MEETING(id), values)).data,
  removeMeeting: async (id: string): Promise<void> => { await apiClient.delete(STAFF.MEETING(id)); },
  addActionItem: async (id: string, item: WorkItemValues & { staff_id: string }): Promise<Meeting> => (await apiClient.post(STAFF.MEETING_ITEMS(id), item)).data,
  editActionItem: async (id: string, taskId: string, item: WorkItemValues): Promise<Meeting> => (await apiClient.put(STAFF.MEETING_ITEM(id, taskId), item)).data,
  removeActionItem: async (id: string, taskId: string): Promise<Meeting> => (await apiClient.delete(STAFF.MEETING_ITEM(id, taskId))).data,
  projects: async (): Promise<ProjectList> => (await apiClient.get(STAFF.PROJECTS)).data,
  project: async (id: string): Promise<Project> => (await apiClient.get(STAFF.PROJECT(id))).data,
  /** Who can work on a new project of this body, or of all of them, or on this one */
  projectPeople: async (of: { org_id?: string | null; project_id?: string }): Promise<MeetingReader[]> =>
    (await apiClient.get(STAFF.PROJECT_PEOPLE, { params: of })).data,
  addProject: async (values: ProjectValues & { org_id: string | null; stage: ProjectStage }): Promise<Project> => (await apiClient.post(STAFF.PROJECTS, values)).data,
  editProject: async (id: string, values: ProjectValues): Promise<Project> => (await apiClient.put(STAFF.PROJECT(id), values)).data,
  removeProject: async (id: string): Promise<void> => { await apiClient.delete(STAFF.PROJECT(id)); },
  updateProject: async (id: string, values: ProjectUpdateValues): Promise<Project> => (await apiClient.post(STAFF.PROJECT_UPDATES(id), values)).data,
  addProjectTask: async (id: string, item: WorkItemValues & { staff_id: string }): Promise<Project> => (await apiClient.post(STAFF.PROJECT_TASKS(id), item)).data,
  editProjectTask: async (id: string, taskId: string, item: WorkItemValues): Promise<Project> => (await apiClient.put(STAFF.PROJECT_TASK(id, taskId), item)).data,
  removeProjectTask: async (id: string, taskId: string): Promise<Project> => (await apiClient.delete(STAFF.PROJECT_TASK(id, taskId))).data,
  fundraising: async (): Promise<FundingList> => (await apiClient.get(STAFF.FUNDING)).data,
  addFundingCall: async (values: FundingValues & Pick<FundingCall, 'org_id' | 'stage'>): Promise<FundingCall> => (await apiClient.post(STAFF.FUNDING, values)).data,
  editFundingCall: async (id: string, values: FundingValues): Promise<FundingCall> => (await apiClient.put(STAFF.FUNDING_CALL(id), values)).data,
  setFundingStage: async (id: string, stage: FundingStage): Promise<FundingCall> => (await apiClient.put(STAFF.FUNDING_STAGE(id), { stage })).data,
  removeFundingCall: async (id: string): Promise<void> => { await apiClient.delete(STAFF.FUNDING_CALL(id)); },
  importLists: async (): Promise<ImportListKind[]> => (await apiClient.get(STAFF.IMPORT)).data,
  /** What importing them would do. Saves nothing. */
  checkImport: async (orgId: string, lists: Partial<Record<ImportListName, string>>): Promise<ImportOutcome> =>
    (await apiClient.post(STAFF.CHECK_IMPORT, { org_id: orgId, lists }, TAKES_LONGER)).data,
  importStaff: async (orgId: string, lists: Partial<Record<ImportListName, string>>, fingerprint: string): Promise<ImportOutcome> =>
    (await apiClient.post(STAFF.IMPORT, { org_id: orgId, lists, fingerprint }, TAKES_LONGER)).data,
  agreements: async (): Promise<AgreementRow[]> => (await apiClient.get(STAFF.AGREEMENTS)).data,
  agreement: async (id: string): Promise<Agreement> => (await apiClient.get(STAFF.AGREEMENT(id))).data,
  /** My own, or the one I am already working on. */
  startAgreement: async (staffId: string): Promise<Agreement> => (await apiClient.post(STAFF.AGREEMENTS, { staff_id: staffId })).data,
  saveAgreement: async (id: string, text: AgreementText): Promise<Agreement> => (await apiClient.put(STAFF.AGREEMENT(id), text)).data,
  signAgreement: async (id: string, signature: string): Promise<Agreement> =>
    (await apiClient.post(STAFF.SIGN_AGREEMENT(id), { signature })).data,
  /** The lead's or HR's answer: a signature, or what has to change. */
  decideAgreement: async (a: Agreement, answer: { signature: string } | { comment: string }): Promise<Agreement> =>
    (await apiClient.post(STAFF.DECIDE_AGREEMENT(a.id), { ...answer, approve: 'signature' in answer, round: a.round })).data,
  saveAgreementPdf: async (a: Pick<Agreement, 'id' | 'full_name'>): Promise<void> =>
    saveFile((await apiClient.get(STAFF.AGREEMENT_PDF(a.id), { responseType: 'blob' })).data, `Goals and Learning Agreement - ${a.full_name}.pdf`),
  tasks: async (): Promise<StaffTasksAnswer> => (await apiClient.get(STAFF.TASKS)).data,
  task: async (id: string): Promise<StaffTaskWithNotes> => (await apiClient.get(STAFF.TASK(id))).data,
  addTask: async (values: TaskValues & { staff_id: string }): Promise<StaffTaskWithNotes> => (await apiClient.post(STAFF.TASKS, values)).data,
  editTask: async (id: string, values: Partial<TaskValues>): Promise<StaffTaskWithNotes> => (await apiClient.patch(STAFF.TASK(id), values)).data,
  removeTask: async (id: string): Promise<void> => { await apiClient.delete(STAFF.TASK(id)); },
  updateTask: async (id: string, update: TaskUpdate): Promise<StaffTaskWithNotes> => (await apiClient.post(STAFF.TASK_STATUS(id), update)).data,
  /** The lead or HR: it is done, or not yet and why. */
  decideTask: async (id: string, confirm: boolean, text = ''): Promise<StaffTaskWithNotes> =>
    (await apiClient.post(STAFF.TASK_DECISION(id), { confirm, text })).data,
  commentOnTask: async (id: string, text: string): Promise<StaffTaskWithNotes> => (await apiClient.post(STAFF.TASK_COMMENTS(id), { text })).data,
  /** How every open task of mine is going. */
  checkIn: async (tasks: (TaskUpdate & { id: string })[]): Promise<StaffTasksAnswer> => (await apiClient.post(STAFF.CHECK_IN, { tasks })).data,
  checklists: async (): Promise<Checklists> => (await apiClient.get(STAFF.ONBOARDING)).data,
  /** HR, for those whose checklist didn't start by itself. */
  startChecklist: async (staffId: string): Promise<Checklist> => (await apiClient.post(STAFF.CHECKLIST(staffId))).data,
  removeChecklist: async (staffId: string): Promise<void> => { await apiClient.delete(STAFF.CHECKLIST(staffId)); },
  tickStep: async (staffId: string, stepId: string, done: boolean): Promise<Checklist> =>
    (await apiClient.put(STAFF.CHECKLIST_STEP(staffId, stepId), { done })).data,
  steps: async (): Promise<OnboardingStep[]> => (await apiClient.get(STAFF.STEPS)).data,
  addStep: async (values: StepValues): Promise<OnboardingStep> => (await apiClient.post(STAFF.STEPS, values)).data,
  editStep: async (id: string, values: StepValues): Promise<OnboardingStep> => (await apiClient.put(STAFF.STEP(id), values)).data,
  removeStep: async (id: string): Promise<void> => { await apiClient.delete(STAFF.STEP(id)); },
  leaving: async (): Promise<LeavingList> => (await apiClient.get(STAFF.LEAVING)).data,
  /** None: they stay */
  setLastDay: async (staffId: string, lastDay: string | null): Promise<LeavingList> =>
    (await apiClient.put(STAFF.LAST_DAY(staffId), { last_day: lastDay })).data,
  tickLeavingStep: async (staffId: string, step: string, done: boolean): Promise<LeavingPerson> =>
    (await apiClient.put(STAFF.LEAVING_STEP(staffId, step), { done })).data,
  writeHandover: async (staffId: string, text: string): Promise<LeavingPerson> => (await apiClient.put(STAFF.HANDOVER(staffId), { text })).data,
  answerSurvey: async (staffId: string, answers: LeavingSurvey): Promise<LeavingPerson> => (await apiClient.put(STAFF.SURVEY(staffId), answers)).data,
  setAlumni: async (staffId: string, choice: AlumniChoice): Promise<LeavingPerson> => (await apiClient.put(STAFF.ALUMNI_CHOICE(staffId), choice)).data,
  makeCertificate: async (staffId: string, values: { job_title: string; start_date: string }): Promise<LeavingPerson> =>
    (await apiClient.post(STAFF.CERTIFICATE(staffId), values)).data,
  saveCertificate: async (p: Pick<LeavingPerson, 'staff_id' | 'full_name'>): Promise<void> =>
    saveFile((await apiClient.get(STAFF.CERTIFICATE(p.staff_id), { responseType: 'blob' })).data, `Certificate - ${p.full_name}.pdf`),
  alumni: async (): Promise<Alumnus[]> => (await apiClient.get(STAFF.ALUMNI)).data,
  news: async (): Promise<News> => (await apiClient.get(STAFF.NEWS)).data,
  postNews: async (values: NewsValues & Pick<NewsAudience, 'org_id' | 'department_id'>): Promise<NewsPost> => (await apiClient.post(STAFF.NEWS, values)).data,
  editNews: async (id: string, changes: Partial<NewsValues>): Promise<NewsPost> => (await apiClient.patch(STAFF.NEWS_POST(id), changes)).data,
  removeNews: async (id: string): Promise<void> => { await apiClient.delete(STAFF.NEWS_POST(id)); },
  /** I have read the list as it was then. */
  newsSeen: async (asOf: string): Promise<void> => { await apiClient.put(STAFF.NEWS_SEEN, { as_of: asOf }); },
  links: async (): Promise<StaffLinkList> => (await apiClient.get(STAFF.LINKS)).data,
  addLink: async (values: LinkValues & { kind: LinkKind } & Pick<NewsAudience, 'org_id' | 'department_id'>): Promise<StaffLink> =>
    (await apiClient.post(STAFF.LINKS, values)).data,
  editLink: async (id: string, values: LinkValues): Promise<StaffLink> => (await apiClient.put(STAFF.LINK(id), values)).data,
  removeLink: async (id: string): Promise<void> => { await apiClient.delete(STAFF.LINK(id)); },
  boardRoom: async (): Promise<BoardRoom> => (await apiClient.get(STAFF.BOARD)).data,
  /** I have read the list as it was then. */
  boardSeen: async (asOf: string): Promise<void> => { await apiClient.put(STAFF.BOARD_SEEN, { as_of: asOf }); },
  addToBoard: async (values: BoardValues & { kind: BoardKind }): Promise<BoardItem> => (await apiClient.post(STAFF.BOARD, values)).data,
  editBoardItem: async (id: string, values: BoardValues): Promise<BoardItem> => (await apiClient.put(STAFF.BOARD_ITEM(id), values)).data,
  removeBoardItem: async (id: string): Promise<void> => { await apiClient.delete(STAFF.BOARD_ITEM(id)); },
  polls: async (): Promise<PollList> => (await apiClient.get(STAFF.POLLS)).data,
  startPoll: async (values: PollValues & Pick<NewsAudience, 'org_id' | 'department_id'>): Promise<Poll> => (await apiClient.post(STAFF.POLLS, values)).data,
  answerPoll: async (id: string, answers: PollAnswer[]): Promise<void> => { await apiClient.post(STAFF.POLL_ANSWERS(id), { answers }); },
  pollResults: async (id: string): Promise<PollResults> => (await apiClient.get(STAFF.POLL_RESULTS(id))).data,
  closePoll: async (id: string): Promise<Poll> => (await apiClient.post(STAFF.CLOSE_POLL(id))).data,
  removePoll: async (id: string): Promise<void> => { await apiClient.delete(STAFF.POLL(id)); },
  learning: async (): Promise<Learning> => (await apiClient.get(STAFF.LEARNING)).data,
  addLearning: async (values: LearningValues & LearningAbout): Promise<Learning> => (await apiClient.post(STAFF.LEARNING, values)).data,
  editLearning: async (id: string, values: LearningValues): Promise<Learning> => (await apiClient.put(STAFF.LEARNING_RECORD(id), values)).data,
  removeLearning: async (id: string): Promise<void> => { await apiClient.delete(STAFF.LEARNING_RECORD(id)); },
  calendar: async (first: string, last: string): Promise<Calendar> => (await apiClient.get(STAFF.CALENDAR, { params: { first, last } })).data,
  addToCalendar: async (values: CalendarValues & { kind: CalendarKind } & Pick<NewsAudience, 'org_id' | 'department_id'>): Promise<CalendarEntry> =>
    (await apiClient.post(STAFF.CALENDAR, values)).data,
  /** All of them, if it repeats. */
  editCalendar: async (id: string, values: CalendarValues): Promise<CalendarEntry> => (await apiClient.put(STAFF.CALENDAR_ENTRY(id), values)).data,
  /** Only the one on this day, if it repeats and the day is given. */
  removeFromCalendar: async (id: string, day?: string): Promise<void> => { await apiClient.delete(STAFF.CALENDAR_ENTRY(id), { params: { day } }); },
  emails: async (): Promise<StaffEmails> => (await apiClient.get(STAFF.EMAILS)).data,
  chooseEmails: async (choice: EmailChoice): Promise<StaffEmails> => (await apiClient.put(STAFF.EMAILS, choice)).data,
  sendTestEmail: async (): Promise<void> => { await apiClient.post(STAFF.TEST_EMAIL); },
  dashboard: async (): Promise<Dashboard> => (await apiClient.get(STAFF.DASHBOARD)).data,
  /** Of one body, or of all. */
  saveDashboard: async (what: 'people' | 'tasks' | 'projects', orgId?: string): Promise<void> =>
    saveFile((await apiClient.get(STAFF.DASHBOARD_EXPORT, { params: { what, org_id: orgId }, responseType: 'blob' })).data,
      `voche-staff-${what}-${new Date().toLocaleDateString('en-CA')}.csv`),
  setCheckins: async (orgId: string, every: CheckinEvery): Promise<StaffBody> => (await apiClient.put(STAFF.CHECKINS(orgId), { every })).data,
};
