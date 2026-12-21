import { ArrowUpIcon, PaperclipIcon } from "lucide-react";
import { useRef } from "react";
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupTextarea } from "@/components/ui/input-group";
import { Spinner } from "@/components/ui/spinner";
import type { Attachments } from "@/hooks/useAttachments";
import { ATTACHABLE_TYPES } from "@/lib/constants";
import { cn } from "@/lib/utils";
import { AttachmentList } from "./AttachmentList";

type PromptBoxProps = Omit<React.ComponentProps<typeof InputGroupTextarea>, "value" | "onChange" | "onSubmit"> & {
  label: string;
  submitLabel: string;
  value: string;
  onValueChange: (value: string) => void;
  attachments: Attachments;
  onSubmit: () => void;
  isPending: boolean;
  // What sits beside the send button: a hint, an error or extra tools.
  children?: React.ReactNode;
};

// The one text box in ReCoup, for opening a case and for talking to its agent.
// Enter sends, Shift+Enter adds a line. Files can be picked, pasted or dropped on it.
export function PromptBox({
  label,
  submitLabel,
  value,
  onValueChange,
  attachments,
  onSubmit,
  isPending,
  children,
  className,
  ...textareaProps
}: PromptBoxProps) {
  const filePickerRef = useRef<HTMLInputElement>(null);
  const hasSomethingToSend = value.trim() !== "" || attachments.readyFiles.length > 0;
  const canSubmit = hasSomethingToSend && !attachments.isUploading && !isPending;
  const submit = () => {
    if (canSubmit) onSubmit();
  };

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      onDragOver={(event) => {
        if (event.dataTransfer.types.includes("Files")) event.preventDefault();
      }}
      onDrop={(event) => {
        if (event.dataTransfer.files.length === 0) return;
        event.preventDefault();
        attachments.add(event.dataTransfer.files);
      }}
    >
      <InputGroup className="bg-background shadow-xs">
        {attachments.attachments.length > 0 && (
          <InputGroupAddon align="block-start">
            <AttachmentList attachments={attachments.attachments} remove={attachments.remove} />
          </InputGroupAddon>
        )}
        <InputGroupTextarea
          aria-label={label}
          className={cn("max-h-60 min-h-10", className)}
          value={value}
          onChange={(event) => onValueChange(event.target.value)}
          onPaste={(event) => {
            // Copying from Word or a web page brings a picture along with the text. Keep the text.
            if (event.clipboardData.files.length === 0 || event.clipboardData.types.includes("text/plain")) return;
            event.preventDefault();
            attachments.add(event.clipboardData.files);
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit();
            }
          }}
          {...textareaProps}
        />
        <InputGroupAddon align="block-end" className="flex-wrap">
          <input
            ref={filePickerRef}
            type="file"
            multiple
            hidden
            accept={ATTACHABLE_TYPES}
            onChange={(event) => {
              attachments.add(event.target.files ?? []);
              event.target.value = ""; // so picking the same file again still counts
            }}
          />
          <InputGroupButton
            size="icon-sm"
            aria-label="Attach photos, PDFs or text files"
            title="Attach photos, PDFs or text files"
            aria-disabled={attachments.isFull}
            onClick={() => !attachments.isFull && filePickerRef.current?.click()}
          >
            <PaperclipIcon />
          </InputGroupButton>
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
