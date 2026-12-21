"use client";

import { MailPlusIcon } from "lucide-react";
import { useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { InputGroupButton } from "@/components/ui/input-group";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useSimulateInboundEmail } from "@/hooks/useCaseMutations";

const DEFAULT_FROM_ADDRESS = "billing@acme-health.example";

type SimulateEmailDialogProps = {
  caseId: string;
  // Prefilled as a reply to the last email the agent sent, when there is one.
  lastEmailSent: { to: string; subject: string } | null;
};

// Developer tool: drop an email into the case as if the other side had replied. Stands in for
// the Composio Gmail trigger, through the same webhook.
export function SimulateEmailDialog({ caseId, lastEmailSent }: SimulateEmailDialogProps) {
  const [isOpen, setIsOpen] = useState(false);

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger render={<InputGroupButton size="sm" />}>
        <MailPlusIcon />
        Simulate a reply
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Simulate an inbound email</DialogTitle>
          <DialogDescription>Developer tool. It arrives through the email webhook, as if the other side had replied.</DialogDescription>
        </DialogHeader>
        {/* Mounted only while open, so each opening starts from a fresh reply. */}
        <SimulateEmailForm caseId={caseId} lastEmailSent={lastEmailSent} onDelivered={() => setIsOpen(false)} />
      </DialogContent>
    </Dialog>
  );
}

function SimulateEmailForm({ caseId, lastEmailSent, onDelivered }: SimulateEmailDialogProps & { onDelivered: () => void }) {
  const simulateEmail = useSimulateInboundEmail(caseId);
  const [fromAddress, setFromAddress] = useState(lastEmailSent?.to ?? DEFAULT_FROM_ADDRESS);
  const [subject, setSubject] = useState(lastEmailSent ? `Re: ${lastEmailSent.subject}` : "");
  const [body, setBody] = useState("");

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        simulateEmail.mutate({ fromAddress, subject, body }, { onSuccess: onDelivered });
      }}
    >
      <div className="flex flex-col gap-2">
        <Label htmlFor="simulate-from">From</Label>
        <Input id="simulate-from" type="email" required value={fromAddress} onChange={(event) => setFromAddress(event.target.value)} />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="simulate-subject">Subject</Label>
        <Input id="simulate-subject" value={subject} onChange={(event) => setSubject(event.target.value)} />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="simulate-body">Body</Label>
        <Textarea
          id="simulate-body"
          rows={5}
          required
          placeholder="We've removed the duplicate charge. Your corrected balance is $340."
          value={body}
          onChange={(event) => setBody(event.target.value)}
        />
      </div>
      {simulateEmail.isError && (
        <Alert variant="destructive">
          <AlertDescription>The webhook didn&apos;t accept it: {simulateEmail.error.message}</AlertDescription>
        </Alert>
      )}
      <DialogFooter>
        <DialogClose render={<Button variant="outline" />}>Cancel</DialogClose>
        <Button type="submit" disabled={simulateEmail.isPending}>
          {simulateEmail.isPending ? "Delivering…" : "Deliver to case"}
        </Button>
      </DialogFooter>
    </form>
  );
}
