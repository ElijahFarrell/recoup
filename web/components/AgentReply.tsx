import { Bubble, BubbleContent } from "@/components/ui/bubble";
import { Message, MessageContent } from "@/components/ui/message";
import { LinkedText } from "./LinkedText";

// Something the agent said to the user. Shared by finished and still-streaming replies, so
// nothing shifts when one becomes the other.
export function AgentReply({ text, children }: { text: string; children?: React.ReactNode }) {
  return (
    <Message>
      <MessageContent>
        <Bubble variant="ghost">
          <BubbleContent className="whitespace-pre-wrap">
            <LinkedText text={text} />
          </BubbleContent>
        </Bubble>
        {children}
      </MessageContent>
    </Message>
  );
}
