// The example cases on the landing page. They're made up, and the page says so.

export type ReceiptLine = { date: string; text: string; amount?: string };
export type ExampleCase = { problem: string; company: string; lines: ReceiptLine[]; yourPart: string; refund: string };

export const EXAMPLE_CASES: ExampleCase[] = [
  {
    problem: "I was charged twice",
    company: "Lakeside Dental",
    lines: [
      { date: "Nov 5", text: "You told us", amount: "$186.00" },
      { date: "Nov 5", text: "Found the second charge" },
      { date: "Nov 5", text: "Email written" },
      { date: "Nov 5", text: "You said OK" },
      { date: "Nov 5", text: "Email sent" },
      { date: "Nov 15", text: "No answer. Wrote again" },
      { date: "Nov 15", text: "You said OK" },
      { date: "Nov 19", text: "They agreed" },
      { date: "Nov 28", text: "Money's back", amount: "$186.00" },
    ],
    yourPart: "2 min",
    refund: "$186.00",
  },
  {
    problem: "I forgot to cancel",
    company: "Starz, yearly plan",
    lines: [
      { date: "Nov 9", text: "You told us", amount: "$69.99" },
      { date: "Nov 9", text: "Found the receipt" },
      { date: "Nov 9", text: "Email written" },
      { date: "Nov 9", text: "You said OK" },
      { date: "Nov 9", text: "Next renewal cancelled" },
      { date: "Nov 9", text: "Asked for a refund" },
      { date: "Nov 12", text: "They said yes" },
      { date: "Nov 16", text: "Money's back", amount: "$69.99" },
    ],
    yourPart: "1 min",
    refund: "$69.99",
  },
  {
    problem: "My refund never came",
    company: "Harbor Hotel",
    lines: [
      { date: "Nov 18", text: "You told us", amount: "$412.00" },
      { date: "Nov 18", text: "Found their promise" },
      { date: "Nov 18", text: "Email written" },
      { date: "Nov 18", text: "You said OK" },
      { date: "Nov 26", text: "“You'll have it by Friday”" },
      { date: "Nov 30", text: "It wasn't there. Wrote again" },
      { date: "Nov 30", text: "You said OK" },
      { date: "Dec 3", text: "Money's back", amount: "$412.00" },
    ],
    yourPart: "2 min",
    refund: "$412.00",
  },
];

export const Party = {
  You: "you",
  Recoup: "recoup",
  Them: "them",
  Refund: "refund",
} as const;
export type Party = (typeof Party)[keyof typeof Party];

export const CALENDAR_DAYS = 28;
export const REFUND_DAY = 24;

export const CALENDAR_EVENTS: Record<number, { party: Party; text: string }> = {
  1: { party: Party.You, text: "You tell us, and OK the email" },
  2: { party: Party.Recoup, text: "Our turn to wait" },
  11: { party: Party.You, text: "You OK a firmer email" },
  15: { party: Party.Them, text: "They're “looking into it”" },
  17: { party: Party.Recoup, text: "Still on it" },
  19: { party: Party.Them, text: "They agree" },
  [REFUND_DAY]: { party: Party.Refund, text: "$186.00 is back" },
};
