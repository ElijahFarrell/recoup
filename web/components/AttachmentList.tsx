import { FileTextIcon, ImageIcon, XIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import type { Attachments } from "@/hooks/useAttachments";
import { fileUrl, type AttachedFile } from "@/lib/api";
import { isImage } from "@/lib/constants";
import { cn } from "@/lib/utils";

// Files picked for the message being written.
export function AttachmentList({ attachments, remove }: Pick<Attachments, "attachments" | "remove">) {
  return (
    <ul className="flex w-full flex-wrap gap-2" aria-label="Attached files">
      {attachments.map(({ key, name, uploaded, error }) => (
        <li key={key} className={cn("flex max-w-full items-center gap-1.5 rounded-lg border bg-muted/50 py-0.5 pr-0.5 pl-2 text-sm", error && "border-destructive/50")}>
          {uploaded ? <FileIcon file={uploaded} /> : !error && <Spinner aria-label="Uploading" />}
          <span className="max-w-48 truncate text-foreground">{name}</span>
          {error && (
            <span role="alert" className="text-destructive">
              {error}
            </span>
          )}
          <Button type="button" variant="ghost" size="icon-xs" onClick={() => remove(key)} aria-label={`Remove ${name}`}>
            <XIcon />
          </Button>
        </li>
      ))}
    </ul>
  );
}

// Files on a message that was sent. Each opens in a new tab.
export function SentFiles({ files }: { files: AttachedFile[] }) {
  return (
    <ul className="flex flex-wrap justify-end gap-2" aria-label="Attached files">
      {files.map((file) => (
        <li key={file.id}>
          <a
            href={fileUrl(file.id)}
            target="_blank"
            rel="noreferrer"
            className="flex max-w-64 items-center gap-1.5 overflow-hidden rounded-lg border bg-background text-sm hover:bg-muted"
          >
            {isImage(file.media_type) ? (
              // Served by our API behind the login, so Next's image optimizer can't fetch it.
              // eslint-disable-next-line @next/next/no-img-element
              <img src={fileUrl(file.id)} alt={file.name} loading="lazy" className="max-h-40 object-contain" />
            ) : (
              <span className="flex min-w-0 items-center gap-1.5 px-2.5 py-1.5">
                <FileIcon file={file} />
                <span className="truncate">{file.name}</span>
              </span>
            )}
          </a>
        </li>
      ))}
    </ul>
  );
}

function FileIcon({ file }: { file: AttachedFile }) {
  const Icon = isImage(file.media_type) ? ImageIcon : FileTextIcon;
  return <Icon className="size-4 shrink-0 text-muted-foreground" />;
}
