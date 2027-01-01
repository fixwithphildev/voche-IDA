import { Link } from 'react-router-dom';
import LegalPage, { ContactEmail, type LegalSection } from './LegalPage';

// Based on IDA's privacy policy (id-alliance.org), with what VOCHE itself collects and does.
// Keep it true: when VOCHE starts or stops collecting, sharing or deleting something, change this page too.
const SECTIONS: LegalSection[] = [
  {
    id: 'who-we-are',
    title: 'Who we are',
    body: (
      <>
        <p>
          VOCHE (www.voche.org) is run by the Infectious Disease Alliance (IDA), rue du Pré-de-la-Bichette 1,
          6th floor, 1202 Geneva, Switzerland (Swiss registration number CHE-234.626.262). In this policy,
          "we" means IDA and the VOCHE Team.
        </p>
        <p>
          We are committed to protecting and respecting your privacy. This policy explains what we collect
          when you use VOCHE, why, who can see it, and what you can ask us to do with it.
        </p>
      </>
    ),
  },
  {
    id: 'what-we-collect',
    title: 'Information we collect',
    body: (
      <>
        <p>You can read trials, resources, events and the posts in public communities without an account. If you create one, we keep:</p>
        <ul>
          <li><strong>Your account:</strong> name, email address, the kind of member you are (for example patient, caregiver or healthcare professional), country, language, the organisations, working groups and connections you have and, if you add them, a picture, a short bio and your interests. Passwords are stored only in scrambled form, so we can't read them.</li>
          <li><strong>Proof of who you are:</strong> if you ask to be verified, your licence number, the authority that issued it, your workplace and the document you upload. For companies, the company's details and your role there.</li>
          <li><strong>What you write and share:</strong> posts, comments, reviews, Requests, answers to Requests, messages, reactions, the discussions you follow, the files you attach to posts, answers and messages, surveys, reports and feedback.</li>
          <li><strong>Your profile in the people directory,</strong> if you ask to be in it: your role, country, languages, topics, a link and what you write about yourself.</li>
          <li><strong>A request for a community,</strong> if you ask for one for your organisation: what you write about the organisation, the community and who will run it.</li>
          <li><strong>What you do with trials and events:</strong> trials you save, alerts you set, topics you follow, trials you say you are interested in, your reviews of trials you took part in and your agreement to publish them, referrals from your doctor, consent forms you sign and events you register for.</li>
          <li><strong>Questions you ask the VOCHE Assistant,</strong> and its answers.</li>
          <li><strong>What you agreed to:</strong> which version of the <Link to="/code-of-conduct">Code of Conduct</Link> you accepted, and when.</li>
          <li><strong>Technical information:</strong> when you last signed in, when you downloaded your data, and the internet address and browser used when you send feedback or when a member of our team takes an action.</li>
        </ul>
      </>
    ),
  },
  {
    id: 'health-information',
    title: 'Health information',
    body: (
      <>
        <p>
          VOCHE is about health, so some of what you share can show something about your own health: a condition
          or interest on your profile, a topic you follow, a post, a saved trial, a review of a trial, a survey answer, a question to the assistant or a
          referral from your doctor. This is sensitive information, and you choose whether to give it. We use it
          only to provide the part of VOCHE you are using.
        </p>
        <p>
          The answers you give when you check whether a trial might suit you are used to show you the result and
          are not stored.
        </p>
        <p>
          Posts and comments in the open forum and in public communities can be read by anyone, including people
          without an account. In other communities, only the members and the VOCHE Team can read them, and see the
          events and resources that belong to that community. A community can have committees and working groups,
          which work in the same way. What is in them can also be read by the admins of the community and the committee
          they are in, unless they are hidden. Two or more communities can also run a joint space together: the admins of
          each of them can read what is in it. All of these can have a chat. Only their members can read it, without
          company accounts. Please
          don't put anything there that you want to keep private.
        </p>
        <p>
          Your post in a community can only be shared with another community, or with everyone, if you share it
          yourself. The people there then see it with your name, but not the replies. An announcement speaks for its
          community, so its admins can share it too. One that is shared with everyone also shows in the news on our
          front page. An event or a resource can also be shared by the moderators of its community. Nothing in a
          hidden community can be shared.
        </p>
      </>
    ),
  },
  {
    id: 'google-sign-in',
    title: 'Signing in with Google',
    body: (
      <>
        <p>
          If you sign in with Google, Google gives us your name, your email address, whether that address is
          confirmed, and the number that identifies your Google account. We use them only to create your VOCHE
          account and to sign you in. We store your name, your email address and that number.
        </p>
        <p>
          We never receive your Google password, and we can't see your Gmail, contacts, calendar or files. We
          don't sell the information we get from Google, use it for advertising, or pass it to anyone except the
          companies that host VOCHE for us (see "Who we share information with"). It is removed when your account
          is deleted. You can also disconnect VOCHE at any time in your Google account settings.
        </p>
      </>
    ),
  },
  {
    id: 'how-we-use-it',
    title: 'How we use your information',
    body: (
      <>
        <ul>
          <li>To run your account and show you trials, resources, events, communities and Requests.</li>
          <li>To check licences and companies, so members can trust the labels they see.</li>
          <li>To let you contact other members, and to apply the limits you set on who can contact you.</li>
          <li>To keep VOCHE safe: a member of our team reads new posts, events and resources before they appear. Posts, comments, Requests and the messages in the chats of communities are also checked automatically for harmful content, and the team looks at what is flagged or reported. In a community, its moderators can do that too.</li>
          <li>To send you notifications you can switch on or off, and messages about your account.</li>
          <li>To improve VOCHE, based on your feedback.</li>
        </ul>
        <p>
          We do this because it is needed to provide the service you asked for, because you agreed to it, to keep
          members safe, or because the law requires it. We don't show advertising and we don't sell your information.
        </p>
      </>
    ),
  },
  {
    id: 'who-can-see-it',
    title: 'Who can see your information on VOCHE',
    body: (
      <ul>
        <li><strong>Everyone:</strong> your posts and comments in the open forum and in public communities, and a post that you share with everyone, with your display name, your picture and the files you attached. We show how many people reacted to a post, but not who. If you are a member of an organisation or working group on VOCHE, its member list shows your display name, your role and when you joined, but not your email address. You can leave these lists under "Privacy & Security" on your dashboard.</li>
        <li><strong>Everyone, if you review a trial:</strong> your ratings, what you wrote and when you took part, with your display name. You can choose to be shown as "Anonymous participant" instead. The VOCHE Team can still see who wrote it.</li>
        <li><strong>The members of a community, committee, working group or joint space you join:</strong> your display name, picture and role there, when you joined, whether you are a verified health worker, and what you write in it, with the files you attached. Its moderators also see your name on the events and resources you send in. Its admins also see what you write to them when you ask to join. In a committee or working group that isn't hidden, the admins of the community and the committee it is in can see all this too, and in a joint space the admins of each community that runs it. So can the VOCHE Team, everywhere.</li>
        <li><strong>The moderators of a community:</strong> the posts, replies and chat messages that were reported there, with the reason and what the person who reported it wrote, but not who that was. They also see how often someone was warned in that community, whether someone is muted, and the last day of a guest. The VOCHE Team sees this too.</li>
        <li><strong>The people who run an event you register for:</strong> your display name. These are the VOCHE Team and, for an event of a community, its moderators. Other people only see how many registered.</li>
        <li><strong>The people who approve resources:</strong> the VOCHE Team and, in a community, its moderators can correct a resource you shared, or take it out and tell you why. You can change it or take it out yourself too. The recording and slides of an event are also shown with the resources.</li>
        <li><strong>The VOCHE admins:</strong> your request for a community, with your name and email address. If they say yes, what you wrote about its purpose is shown on its page.</li>
        <li><strong>Signed-in members:</strong> the Requests you publish. Answers to a Request are seen by the person who posted it and the VOCHE Team.</li>
        <li><strong>The people directory:</strong> you are only in it if you ask for it, and you can leave at any time. Signed-in members then see your display name, picture, the kind of member you are (for example patient), whether you are verified, the organisations you show and what you wrote for it. They never see your email address, health condition or licence number there. The VOCHE Team reads your profile first. Companies can't find patients or caregivers there, and people you blocked can't find you.</li>
        <li><strong>Your calendar in another app:</strong> only if you ask for it, we make a private link that puts the events of your communities in the calendar on your phone or computer. Anyone who has that link can see those events, and the company behind the calendar app gets them. The link has no name or email address in it, and you can stop it at any time.</li>
        <li><strong>People you chat with:</strong> the messages and files in that chat. In the chat of a community, committee, working group or joint space these are all its members except company accounts, also those who join later, and its moderators can delete a message. In a group chat they are the people in it, also those who are added later. The VOCHE Team does not read chats. But if someone reports a message, the team sees that message, can open its files until the report is decided, and can delete it. If it was in the chat of a community, its moderators see it too.</li>
        <li><strong>Companies:</strong> can't connect with patients or caregivers. They can only write to each other about a Request that the VOCHE Team approved and the patient or caregiver answered.</li>
        <li><strong>Your doctor:</strong> if a healthcare professional refers you to a trial, you both see the referral, their notes and its progress.</li>
        <li><strong>Trial teams:</strong> we may share your name and contact details with a trial's team only after you sign the consent form for that trial.</li>
        <li><strong>People who run surveys:</strong> your answers. If you choose to answer anonymously, we don't store who you are with your answers.</li>
        <li><strong>The VOCHE Team:</strong> what it needs to check licences, review content, handle reports and help you. When the team opens a licence document, this is recorded.</li>
      </ul>
    ),
  },
  {
    id: 'sharing',
    title: 'Who we share information with',
    body: (
      <>
        <p>
          We do not sell or trade your personal information. We share it outside VOCHE only with your consent,
          where the law requires it, where it is needed to protect our rights or someone's safety, and with the
          companies that provide the technology VOCHE runs on:
        </p>
        <ul>
          <li><strong>Neon</strong> (database and files), <strong>Render</strong> (the VOCHE server) and <strong>Upstash</strong> (short-term storage): in Frankfurt, Germany.</li>
          <li><strong>Vercel:</strong> delivers the website's pages to your browser, from servers around the world.</li>
          <li><strong>Google:</strong> sign-in, if you use it, and the fonts on our pages. Your browser loads the fonts from Google, which means Google receives your internet address.</li>
          <li><strong>Brevo</strong> (a company in France): sends the emails from VOCHE. It receives your email address and the text of the email.</li>
          <li><strong>Google Gemini:</strong> the VOCHE Assistant can use it to write answers. When it does, your question and the recent part of that chat are sent to Google, without your name or email address. Please don't type names, addresses or medical record details into the assistant.</li>
        </ul>
        <p>
          Some of these companies are based in, or have staff in, countries outside Switzerland and the European
          Union, including the United States.
        </p>
      </>
    ),
  },
  {
    id: 'staff',
    title: 'If you work for IDA or a partner body',
    body: (
      <>
        <p>
          VOCHE has a staff area for the people who work for IDA and for the bodies that run VOCHE with it: the
          Global Health Finance Coalition, the Primary Healthcare Coalition, Global Left and Global Infectious
          Disease. It has its own login, apart from any VOCHE account you have. If you work for one of them, we
          also keep:
        </p>
        <ul>
          <li><strong>Your work details:</strong> name, email address, the body and department you work for, your role, job title, lead and HR contact, and when you last used the staff area.</li>
          <li><strong>What you add yourself:</strong> for example your pronouns, location, working days, skills and a link to a profile.</li>
          <li><strong>Your contract details:</strong> the type of contract, weekly hours, and start and end date.</li>
          <li><strong>Your goals and learning agreements:</strong> what you will deliver and learn, comments that ask for changes, and the typed signatures with their dates.</li>
          <li><strong>Your work:</strong> your tasks and deliverables, how far they are, comments on them and your regular check-ins, the projects and calls for funding you look after or work on, and the meeting notes that name you.</li>
          <li><strong>What you learn:</strong> the learning goals you have reached, the courses and trainings you have finished, and your notes and links about them.</li>
          <li><strong>Your answers to short polls:</strong> each poll says before you answer whether it is anonymous. For an anonymous poll we keep a list of who has answered, so that nobody answers twice, but not which answers are yours.</li>
          <li><strong>Joining and leaving:</strong> the checklists for your first and last weeks and, when you leave, your handover, your answers to the exit survey and your work certificate.</li>
          <li><strong>Calendar and emails:</strong> the days you say you are away, without a reason, and which emails you want from the staff area.</li>
        </ul>
        <p>
          Most of this comes from you, your lead or HR. HR can also bring in the lists it kept before VOCHE, with
          work and contract details, agreements and deliverables, also of people who have already left.
        </p>
        <p>
          We use this to run the staff area, to agree on goals with you, to plan and follow our work, and to manage
          your work with us. Who can see it:
        </p>
        <ul>
          <li><strong>The people of your body:</strong> your name, role, job details and what you add yourself, the days you are away, and the projects and calls for funding you work on. On the day you start, a welcome post shows them your name, job title and department. You can change or remove it.</li>
          <li><strong>The people you work with:</strong> your department, and those who have the same lead, can see your deliverables and the tasks that are shared with the team. Those who work on a project with you can see your tasks in it and the comments on them. Meeting notes, with what you agreed to do, are for everyone the meeting is for.</li>
          <li><strong>Your lead:</strong> also your email address, contract details, agreements, all your tasks and check-ins, what you learn, your checklists and your handover.</li>
          <li><strong>The admins of your body:</strong> also your email address and when you last used the staff area.</li>
          <li><strong>HR and management</strong> (the Executive Director): all of this, for every body. They can download lists of people, tasks and projects, and each download is recorded. They see your answers to a poll with names. The results of an anonymous poll show only once it is closed and at least 5 people have answered. Only HR can read your answers to the exit survey.</li>
          <li><strong>The IT department:</strong> what the people of every body can see, your email address and when you last used the staff area, but not your contract details, agreements, check-ins, learning, answers to polls or exit survey.</li>
          <li><strong>The board:</strong> its papers, minutes and resolutions are only for its members. The IT department decides who gets access. HR, management and the admins of a body can see who has it, but only members of the board can open the board room.</li>
        </ul>
        <p>Before you sign an agreement for the first time, only you can open it.</p>
        <p>
          Your access ends after your last day. We keep your records only as long as we need them or the law
          requires it. Colleagues can find you in the list of former colleagues only if you agree, but HR,
          management and the IT department see everyone who has left. Deleting your VOCHE account does not delete
          your staff records. To ask for a copy, a correction or deletion, write to HR or to <ContactEmail />.
        </p>
      </>
    ),
  },
  {
    id: 'partners',
    title: 'If you work with us from outside',
    body: (
      <p>
        The staff area can hold the name and contact details of people who don't work for us, such as the
        partners in a proposal for funding, or a guest whose name is in the notes of a meeting. We use them only
        for that work, and the staff it is for can see them. To find out what we have about you, or to have it
        corrected or removed, write to <ContactEmail />.
      </p>
    ),
  },
  {
    id: 'cookies',
    title: 'Cookies',
    body: (
      <p>
        VOCHE uses one cookie of its own to keep you signed in, for up to 24 hours. The staff login has its own
        cookie, which lasts up to 8 hours. Your browser also remembers a few settings on your own device. If you use Google sign-in, Google may set its own cookies. We
        don't use advertising or tracking cookies. You can block cookies in your browser, but then you can't stay
        signed in.
      </p>
    ),
  },
  {
    id: 'security',
    title: 'Data security',
    body: (
      <p>
        We take reasonable measures to protect your information from unauthorised access, change or loss.
        Connections to VOCHE are encrypted, licence documents and files attached to posts, answers and messages are kept private and
        opened through links that stop working after a few minutes, and important actions by our team are recorded.
        No website can promise complete security.
      </p>
    ),
  },
  {
    id: 'how-long',
    title: 'How long we keep it, and deleting your account',
    body: (
      <>
        <p>
          We keep your information while you have an account. You can delete single posts, messages and assistant
          chats yourself at any time, and you can delete your account from your dashboard. Deletion happens after
          7 days. If you sign in before then, it is cancelled.
        </p>
        <p>When your account is deleted:</p>
        <ul>
          <li><strong>Removed:</strong> your name, email address, country, picture, profile, your place in the people directory, licence details and documents, files you attached to posts or sent in chats, saved trials, topics you follow, alerts, notifications, your requests for a community, memberships of organisations, working groups and communities, and the link to your Google account.</li>
          <li><strong>Kept, shown as "Deleted User":</strong> your posts, comments, reviews, messages, Requests and answers, so that conversations with other people still make sense.</li>
          <li><strong>Kept, but not shown to other members:</strong> assistant chats you did not delete, your connections and the people you blocked, survey answers, event registrations, trial referrals and signed consent forms, which include the name you signed with, and the record of actions taken on VOCHE.</li>
        </ul>
        <p>
          If you want any of what is kept to be deleted too, write to us. We will delete it unless the law
          requires us to keep it.
        </p>
        <p>
          We make encrypted copies of VOCHE, normally one a day, so that we can bring it back if something goes wrong.
          We keep each copy for up to about five weeks. What you delete is still in the older copies until they
          are deleted too. If we ever have to use a copy, accounts that were deleted after it was made are deleted again.
        </p>
      </>
    ),
  },
  {
    id: 'your-rights',
    title: 'Your rights',
    body: (
      <>
        <p>
          You have the right to ask for a copy of the personal information we hold about you, and to ask us to
          correct or delete it. You can also object to how we use it, ask us to limit that use, and take back a
          consent you gave. Taking back consent does not affect what was done before. You can change most of your
          details yourself on your dashboard, and choose which notifications you get.
        </p>
        <p>
          You can download a copy of your information yourself, at any time: on your dashboard, open "Privacy &
          Security" and choose "Download my data". The file also says what is not in it, such as files you
          uploaded or your staff records. Write to us if you need those.
        </p>
        <p>
          To use these rights, write to <ContactEmail />. You can also complain to the data protection authority
          where you live. In Switzerland this is the Federal Data Protection and Information Commissioner (FDPIC).
        </p>
      </>
    ),
  },
  {
    id: 'age',
    title: 'Children',
    body: (
      <p>
        VOCHE accounts are for people aged 18 or over. If you care for a child, please use your own account as a
        caregiver, and don't share details that identify the child. If you think a child has an account, write to
        us and we will remove it.
      </p>
    ),
  },
  {
    id: 'changes',
    title: 'Changes to this policy',
    body: (
      <p>
        We may update this policy from time to time, and the date at the top shows when we last did. If a change
        affects how we use your information, we will tell you on VOCHE before it applies.
      </p>
    ),
  },
  {
    id: 'contact',
    title: 'Contact',
    body: (
      <p>
        If you have questions about this policy or your information, write to <ContactEmail />. See also
        our <Link to="/terms">Terms of Service</Link>.
      </p>
    ),
  },
];

export default function Privacy() {
  return (
    <LegalPage
      title="Privacy Policy"
      description="What VOCHE collects, why, who can see it, and the choices you have."
      sections={SECTIONS}
    />
  );
}
