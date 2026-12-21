import { ArrowUpIcon } from "lucide-react";
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupTextarea } from "@/components/ui/input-group";
import { Spinner } from "@/components/ui/spinner";
import { cn } from "@/lib/utils";

type PromptBoxProps = Omit<React.ComponentProps<typeof InputGroupTextarea>, "value" | "onChange" | "onSubmit"> & {
  label: string;
  submitLabel: string;
  value: string;
  onValueChange: (value: string) => void;
  onSubmit: () => void;
  isPending: boolean;
  // What sits beside the send button: a hint, an error or extra tools.
  children?: React.ReactNode;
};

// The one text box in Chase, for opening a case and for talking to its agent.
// Enter sends, Shift+Enter adds a line.
export function PromptBox({ label, submitLabel, value, onValueChange, onSubmit, isPending, children, className, ...textareaProps }: PromptBoxProps) {
  const canSubmit = value.trim() !== "" && !isPending;
  const submit = () => {
    if (canSubmit) onSubmit();
  };

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <InputGroup className="bg-background shadow-xs">
        <InputGroupTextarea
          aria-label={label}
          className={cn("max-h-60 min-h-10", className)}
          value={value}
          onChange={(event) => onValueChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit();
            }
          }}
          {...textareaProps}
        />
        <InputGroupAddon align="block-end">
          {children}
          {/* aria-disabled, not disabled: InputGroup greys out the whole box around a disabled control. */}
          <InputGroupButton type="submit" variant="default" size="icon-sm" className="ml-auto aria-disabled:opacity-40" aria-disabled={!canSubmit} aria-label={submitLabel}>
            {isPending ? <Spinner /> : <ArrowUpIcon />}
          </InputGroupButton>
        </InputGroupAddon>
      </InputGroup>
    </form>
  );
}
