import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Plus } from 'lucide-react';
import { Card } from '../ui/card';
import { FRAME } from './Band';

const LINK = 'font-medium text-primary-color underline underline-offset-2';

/** What the Terms, the Privacy Policy and the pages themselves say, in short: change it here when one of them changes. */
const QUESTIONS: { question: string; answer: ReactNode }[] = [
  {
    question: 'What is VOCHE?',
    answer: (
      <>
        <p>VOCHE stands for Voices of Community for Health Equity. It is one place where patients, caregivers, health workers, researchers and organisations meet, learn from each other and work together.</p>
        <p>It is hosted by the Infectious Disease Alliance.</p>
      </>
    ),
  },
  {
    question: 'Who can join, and is it free?',
    answer: <p>Everyone who is 18 or over can join. Creating an account and joining a community costs nothing. If you care for a child, please use your own account.</p>,
  },
  {
    question: 'Do I need an account?',
    answer: (
      <>
        <p>Not to look around. Without one you can search for clinical trials, see events and resources, and read the open communities.</p>
        <p>You need an account to join a community, write, send messages or register for an event. <Link to="/signup" className={LINK}>Create an account</Link>.</p>
      </>
    ),
  },
  {
    question: 'What is a community, and how do I join one?',
    answer: <p>It is a group of people with the same health topic or goal, and it has its own space on VOCHE. Choose one in the <Link to="/community" className={LINK}>list of communities</Link>. Some let you in at once. In others you ask first, or you need an invitation.</p>,
  },
  {
    question: 'Who can see what I write?',
    answer: (
      <>
        <p>That depends on where you write it. Everyone can read an open community. What you write in a community for members only is for its members and the people who look after VOCHE.</p>
        <p>Only the people in a chat can read it, unless one of them reports a message. The <Link to="/privacy" className={LINK}>Privacy Policy</Link> explains all of it.</p>
      </>
    ),
  },
  {
    question: 'What is a clinical trial?',
    answer: <p>It is a study in which people help to find out if a treatment, a vaccine or a test is safe and works. Taking part is always your own choice, and you can stop at any time.</p>,
  },
  {
    question: 'How do I find a trial, and can I take part?',
    answer: (
      <>
        <p>Search on the <Link to="/trials" className={LINK}>clinical trials page</Link>. Each trial says what it is about and who it is for.</p>
        <p>The trial's own team decides who can take part, and explains the study to you before anything is decided. A trial on VOCHE is not a recommendation, so please talk to your doctor too.</p>
      </>
    ),
  },
  {
    question: 'What can I do if I see something wrong or hurtful?',
    answer: <p>Sign in and press Report. The people who look after that community or the VOCHE Team will check it. The person who wrote it will not know that it was you.</p>,
  },
  {
    question: 'Can my organisation have its own community?',
    answer: <p>Yes, it can <Link to="/communities/apply" className={LINK}>ask for a community</Link>. It is free for members of the Infectious Disease Alliance (IDA). Other organisations pay a yearly fee, which we agree on with you first.</p>,
  },
];

/** What people ask before they join, on the front page. The browser itself opens and closes the answers. */
export function Questions() {
  return (
    <section aria-labelledby="questions" className={`${FRAME} grid grid-cols-1 items-start gap-8 py-12 md:py-16 lg:grid-cols-[19rem_minmax(0,1fr)] lg:gap-12`}>
      <div className="space-y-4 lg:sticky lg:top-24">
        <h2 id="questions" className="text-balance text-3xl font-semibold tracking-tight md:text-4xl">Frequently asked questions</h2>
        <p className="text-lg text-muted-foreground">Press a question to read the answer.</p>
        <p className="text-muted-foreground">
          Is your question not here? Write to us: <a href="mailto:info@id-alliance.org" className={LINK}>info@id-alliance.org</a>
        </p>
      </div>
      <Card className="divide-y divide-border overflow-hidden rounded-2xl">
        {QUESTIONS.map(({ question, answer }, index) => (
          <details key={question} className="group" open={index === 0}>
            <summary className="flex cursor-pointer list-none items-start gap-4 p-5 -outline-offset-4 hover:bg-muted/50 [&::-webkit-details-marker]:hidden">
              <Plus size={20} className="mt-0.5 shrink-0 text-primary-color transition-transform group-open:rotate-45" aria-hidden="true" />
              <h3 className="font-semibold">{question}</h3>
            </summary>
            <div className="max-w-3xl space-y-3 pb-6 pl-14 pr-5 text-muted-foreground">{answer}</div>
          </details>
        ))}
      </Card>
    </section>
  );
}
