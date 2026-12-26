// What the privacy page says. Everything here describes what the code does, so change them together.

export const PRIVACY_UPDATED = "December 25, 2026";

export type PrivacySection = { id: string; title: string; paragraphs: string[]; points?: { name: string; text: string }[] };

export const PRIVACY_SECTIONS: PrivacySection[] = [
  {
    id: "short",
    title: "The short version",
    paragraphs: [
      "Recoup uses what you give it to get your money back, and for nothing else. It isn't sold, there are no ads, and it isn't used to train AI.",
      "You can delete a case or your whole account at any time, and disconnect your email whenever you like.",
    ],
  },
  {
    id: "kept",
    title: "What Recoup keeps",
    paragraphs: ["It keeps this until you delete it:"],
    points: [
      { name: "Your name and email address", text: "from when you signed in." },
      { name: "Your cases", text: "what you wrote, the bills and receipts you attached, the emails it drafted, and the answers that came back." },
      { name: "The accounts you connect", text: "which ones, and the address of each email account." },
      { name: "Facts about you", text: "such as your insurer or how you sign your emails. You can see, change and delete each one in Settings." },
      { name: "Feedback you give", text: "your thumbs up or down and your note. The person who runs Recoup reads it, with your name, the kind of case and which tools the agent used. They're shown the case itself only if you tick the box to share a copy." },
      { name: "What each case cost to run", text: "so it can stay free. This stays after you delete a case, without anything that was in it." },
    ],
  },
  {
    id: "email",
    title: "Your email and other accounts",
    paragraphs: [
      "Connecting an account is your choice, and Recoup never sees its password. It searches your email for what belongs to a case. If Gmail is connected, it also looks once a day for charges you may want back and asks you about them, and it checks the conversations it started for answers.",
      "It only sends an email after you've said OK to that exact email. The one exception is a case you gave full access.",
      "Emails and files that a case needed are kept with the case. The rest of your mailbox isn't copied.",
      "When a website wants you to sign in, you can give Recoup your password for it. Recoup types it into that website once and doesn't keep it, and the AI never sees it. You stay signed in there until you forget the logins on the Connectors page.",
    ],
  },
  {
    id: "health",
    title: "Medical bills and health information",
    paragraphs: [
      "A medical bill can show where you were treated and what for. Recoup only has that if you attach it, write it, or connect an account it's in, and it uses it only to work on your case.",
      "It goes to the third-party providers Recoup runs on, and into the emails you approve, to whoever they're addressed to. To nobody else. Deleting the case deletes it.",
      "Recoup isn't a doctor's office or an insurer, so the US health privacy law HIPAA doesn't cover what you share here.",
    ],
  },
  {
    id: "others",
    title: "Who else handles it",
    paragraphs: [
      "Recoup uses third-party providers for hosting, signing in, connecting your accounts, browsing websites and AI. Each one gets only what its part needs.",
      "To look something up on the web, such as a company's support address, Recoup sends a short question. Before it goes out, Recoup checks it for your name, email address, and account or phone numbers, and stops it if one is in there.",
      "The AI providers read your case to write its next step, and only ones that keep nothing afterwards are used.",
    ],
  },
  {
    id: "deleting",
    title: "Deleting it",
    paragraphs: [
      "Delete a case from its details, or your account in Settings. It's gone from Recoup right away, and your connected accounts, saved website sign-ins and login follow. Backups of the database are gone within a day.",
      "What stays is a note that something was deleted and when, and what it cost to run. Emails that were sent stay in your own mailbox, and Slack messages stay in Slack.",
    ],
  },
  {
    id: "small-print",
    title: "The rest",
    paragraphs: [
      "The only cookies are the ones that sign you in and keep you signed in. There are no trackers and no analytics.",
      "Recoup is a small project run by one person, who can reach the database to keep it working. If this page changes, the date at the top does too.",
    ],
  },
];
