import { Link } from 'react-router-dom';
import { CONDUCT_UPDATED } from './conduct';
import LegalPage, { ContactEmail, type LegalSection } from './LegalPage';

const SECTIONS: LegalSection[] = [
  {
    id: 'who',
    title: 'Who follows it',
    body: (
      <p>
        VOCHE brings patients, caregivers, healthcare professionals, researchers, organisations and companies
        together. Everyone who takes part follows this Code of Conduct, also the VOCHE Team. It applies to posts,
        replies, messages, Requests, events, resources and profiles. You can read VOCHE without accepting it, but
        you can't post or write to other members.
      </p>
    ),
  },
  {
    id: 'respect',
    title: 'Be kind and respectful',
    body: (
      <ul>
        <li>Many people here are ill, or care for someone who is. Write as you would speak to them in person.</li>
        <li>You can disagree with an idea. Don't attack the person.</li>
        <li>No insults, threats, harassment or sexual comments.</li>
        <li>No discrimination because of someone's health, disability, age, gender, sexual orientation, origin, religion or beliefs.</li>
      </ul>
    ),
  },
  {
    id: 'health',
    title: 'Take care with health information',
    body: (
      <ul>
        <li>Share what you have been through. Don't tell others what treatment to take, stop or change. Only qualified professionals may give medical advice.</li>
        <li>Say where a health fact comes from, and don't promote treatments that are not proven.</li>
        <li>Healthcare professionals: general information is welcome, but a post does not replace seeing a patient.</li>
        <li>If you think a medicine or a trial treatment has harmed you, tell your doctor or the trial team first.</li>
      </ul>
    ),
  },
  {
    id: 'privacy',
    title: 'Protect privacy',
    body: (
      <ul>
        <li>Anyone can read posts and replies, also without an account. Think about what you share about your own health.</li>
        <li>Don't share another person's name, picture, contact details or health information without their permission.</li>
        <li>Don't share private messages without the permission of the person who wrote them.</li>
        <li>Healthcare professionals: never share anything that could identify a patient.</li>
      </ul>
    ),
  },
  {
    id: 'honesty',
    title: 'Be honest',
    body: (
      <ul>
        <li>Be yourself. Don't pretend to be someone else, or to have a job or qualification you don't have.</li>
        <li>If you are paid by a company, or gain from something you recommend, say so.</li>
        <li>Don't share claims you know are false.</li>
      </ul>
    ),
  },
  {
    id: 'no-selling',
    title: 'No advertising or spam',
    body: (
      <ul>
        <li>Don't advertise or sell in posts, replies or messages, and don't ask members for money.</li>
        <li>Don't post the same thing again and again.</li>
        <li>Companies contact patients and caregivers only in the way the <Link to="/terms">Terms of Service</Link> allow.</li>
      </ul>
    ),
  },
  {
    id: 'checks',
    title: 'How we keep VOCHE safe',
    body: (
      <ul>
        <li>The VOCHE Team checks every new post, event and resource before others can see it. We tell you when yours is published, or why it isn't.</li>
        <li>Posts, replies and Requests are also checked automatically for harmful content. The automatic check never deletes anything: a person decides.</li>
        <li>You can report a post, a reply, a message or a person, and you can block anyone. The person you report is not told who reported them. If you report something in a community, its moderators can read what you wrote, but not who you are.</li>
      </ul>
    ),
  },
  {
    id: 'breaking-the-rules',
    title: 'When someone breaks the rules',
    body: (
      <>
        <p>
          Depending on how serious it is, the VOCHE Team can hide or remove what was written, give a warning, close
          an account for some time or close it for good. In a community, its moderators can also remove a post, a
          reply or a message in its chat, give a warning, or mute someone there for up to 30 days: that person can read, but not write. We
          always say why. If you think a decision about you was wrong, write
          to <ContactEmail /> and we will look at it again.
        </p>
      </>
    ),
  },
  {
    id: 'emergency',
    title: 'If someone is in danger',
    body: (
      <p>
        <strong>Call your local emergency number.</strong> VOCHE can't help in an emergency. If a post makes you
        worry about someone's safety, please report it too, so that the team sees it.
      </p>
    ),
  },
];

export default function CodeOfConduct() {
  return (
    <LegalPage
      title="Code of Conduct"
      description="How we treat each other on VOCHE."
      updated={CONDUCT_UPDATED}
      sections={SECTIONS}
    />
  );
}
