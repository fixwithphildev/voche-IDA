import { Link } from 'react-router-dom';
import LegalPage, { ContactEmail, type LegalSection } from './LegalPage';

// Uses IDA's legal disclaimer and logo rules (id-alliance.org) and the rules VOCHE already applies.
const SECTIONS: LegalSection[] = [
  {
    id: 'about',
    title: 'About these terms',
    body: (
      <p>
        VOCHE (www.voche.org) is run by the Infectious Disease Alliance (IDA), Geneva, Switzerland. By creating an
        account or using VOCHE, you agree to these terms and to our <Link to="/privacy">Privacy Policy</Link>. If
        you do not agree, please don't use VOCHE. To post or write to other members, you also accept our{' '}
        <Link to="/code-of-conduct">Code of Conduct</Link>.
      </p>
    ),
  },
  {
    id: 'not-medical-advice',
    title: 'VOCHE is not medical advice',
    body: (
      <>
        <p>
          Everything on VOCHE, including posts, resources, trial information and answers from the VOCHE Assistant,
          is for general information only. It does not replace a doctor. Always talk to a healthcare professional
          about your own health, and don't stop or delay treatment because of something you read here.
        </p>
        <p><strong>In an emergency, call your local emergency number.</strong> VOCHE can't help in an emergency.</p>
      </>
    ),
  },
  {
    id: 'trials',
    title: 'Clinical trials',
    body: (
      <p>
        Trial information comes from public registers and from the people who run the trials, and may be out of
        date. Being listed on VOCHE does not mean we recommend a trial. The eligibility check is only a first
        guide: the trial's own team decides who can take part, and explains the study to you before anything is
        done. Taking part is always your choice, and you can withdraw at any time.
      </p>
    ),
  },
  {
    id: 'your-account',
    title: 'Your account',
    body: (
      <ul>
        <li>You must be 18 or over to have an account.</li>
        <li>Give correct information, including what kind of member you are, and keep it up to date.</li>
        <li>Keep your password to yourself. Tell us if you think someone else has used your account.</li>
        <li>You can delete your account at any time from your dashboard.</li>
        <li>The staff area is only for people who work for IDA or a body that runs VOCHE with it. The IT department and HR decide who has access. Keep your one-time code and staff password to yourself.</li>
      </ul>
    ),
  },
  {
    id: 'verification',
    title: 'Verification and trust labels',
    body: (
      <p>
        Healthcare professionals, organisations and companies can be asked for documents that show who they are.
        Giving false documents, or claiming to be someone you are not, ends your access to VOCHE. A label means
        that we checked the documents we were given. It is not a promise about a person's advice or conduct.
      </p>
    ),
  },
  {
    id: 'community-rules',
    title: 'How to behave on VOCHE',
    body: (
      <>
        <p>VOCHE is a safe space for support and information. Please be respectful and constructive. Do not:</p>
        <ul>
          <li>give medical advice unless you are a qualified professional, or promote treatments that are not proven;</li>
          <li>harass, threaten, insult or discriminate against anyone;</li>
          <li>share another person's private or health information without their permission;</li>
          <li>post spam, misleading claims or hidden advertising;</li>
          <li>break the law, or try to harm VOCHE or get around its safety limits.</li>
        </ul>
        <p>The <Link to="/code-of-conduct">Code of Conduct</Link> explains this in more detail and is part of these terms.</p>
        <p>You can report a post, a message or a person, and you can block anyone.</p>
      </>
    ),
  },
  {
    id: 'requests-and-companies',
    title: 'Requests and companies',
    body: (
      <>
        <p>
          Some Requests are checked by the VOCHE Team before they are published, and we may ask for changes or
          refuse one. Any arrangement you make with another member through a Request is between the two of you.
          IDA is not part of it.
        </p>
        <p>
          Companies may contact patients and caregivers only about a Request that the VOCHE Team approved and the
          patient or caregiver answered. Moving people to another channel to avoid this rule is not allowed.
        </p>
      </>
    ),
  },
  {
    id: 'your-content',
    title: 'What you post',
    body: (
      <p>
        The VOCHE Team checks new posts, events and resources before others can see them, and can decide not to
        publish one. What you post stays yours. You allow us to store it and show it on VOCHE so the service can work. Only post
        what you have the right to share. Posts and comments stay after you delete your account, shown as "Deleted
        User", unless you delete them first or ask us to.
      </p>
    ),
  },
  {
    id: 'moderation',
    title: 'Removing content and closing accounts',
    body: (
      <p>
        We may remove content, or suspend or close an account, if these terms or the Code of Conduct are broken or someone could be
        harmed. The moderators of a community can remove what was written there, and warn someone or stop them from writing
        there for some time. Reports about side effects or legal matters may be passed to the people responsible for them. If
        you think we made a mistake, write to us and we will look at it again.
      </p>
    ),
  },
  {
    id: 'ida-name',
    title: "IDA's and VOCHE's names and logos",
    body: (
      <p>
        Please don't use the IDA or VOCHE name or logo in a way that suggests we endorse a product, service,
        publication or position. IDA member organisations follow the logo rules in the IDA Member Package.
      </p>
    ),
  },
  {
    id: 'responsibility',
    title: 'Our responsibility',
    body: (
      <>
        <p>
          We try to keep the information on VOCHE accurate, complete and up to date, and to keep VOCHE running, but
          we make no guarantees about its accuracy, reliability or availability. You use it at your own risk, and
          as far as the law allows, IDA is not liable for errors in the content or for actions taken because of
          it. Nothing here limits responsibility that the law does not let us limit.
        </p>
        <p>
          Links to other websites are not a recommendation, and we are not responsible for what those websites
          say or do.
        </p>
      </>
    ),
  },
  {
    id: 'law',
    title: 'Law',
    body: (
      <p>
        These terms follow Swiss law. If you live in a country whose law gives you stronger protection as a
        consumer, you keep that protection.
      </p>
    ),
  },
  {
    id: 'changes',
    title: 'Changes and contact',
    body: (
      <p>
        We may update these terms, and the date at the top shows when we last did. We will tell you on VOCHE about
        important changes before they apply. Questions? Write to <ContactEmail />.
      </p>
    ),
  },
];

export default function Terms() {
  return (
    <LegalPage
      title="Terms of Service"
      description="The rules for using VOCHE, and what you can expect from us."
      sections={SECTIONS}
    />
  );
}
