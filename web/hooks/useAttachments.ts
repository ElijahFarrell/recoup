import { useState } from "react";
import { api, ApiError, type AttachedFile } from "@/lib/api";
import { MAX_FILE_BYTES, MAX_FILES_PER_MESSAGE } from "@/lib/constants";
import { preparePhoto, UnreadablePhoto } from "@/lib/preparePhoto";

// A file picked for the next message. It uploads right away, so sending is instant.
export type Attachment = { key: string; name: string; uploaded?: AttachedFile; error?: string };

export type Attachments = ReturnType<typeof useAttachments>;

export function useAttachments() {
  const [attachments, setAttachments] = useState<Attachment[]>([]);

  const update = (key: string, changes: Partial<Attachment>) =>
    setAttachments((current) => current.map((attachment) => (attachment.key === key ? { ...attachment, ...changes } : attachment)));

  const upload = async (key: string, file: File) => {
    try {
      const content = await preparePhoto(file);
      if (content.size > MAX_FILE_BYTES) {
        update(key, { error: "Over 4 MB. Try a smaller scan, or only the pages that matter." });
        return;
      }
      update(key, { uploaded: await api.uploadFile(file.name, content) });
    } catch (error) {
      update(key, { error: explain(error) });
    }
  };

  const add = (files: Iterable<File>) => {
    const picked = [...files].slice(0, MAX_FILES_PER_MESSAGE - attachments.length).map((file) => ({ key: crypto.randomUUID(), file }));
    setAttachments((current) => [...current, ...picked.map(({ key, file }) => ({ key, name: file.name }))]);
    for (const { key, file } of picked) void upload(key, file);
  };

  const remove = (key: string) => {
    const removed = attachments.find((attachment) => attachment.key === key);
    // If this fails, the server deletes it within a day anyway: it was never sent.
    if (removed?.uploaded) api.discardFile(removed.uploaded.id).catch(() => {});
    setAttachments((current) => current.filter((attachment) => attachment.key !== key));
  };

  return {
    attachments,
    // Files that failed stay visible with their reason, but don't go out with the message.
    readyFiles: attachments.flatMap((attachment) => attachment.uploaded ?? []),
    isUploading: attachments.some((attachment) => !attachment.uploaded && !attachment.error),
    isFull: attachments.length >= MAX_FILES_PER_MESSAGE,
    add,
    remove,
    clear: () => setAttachments([]),
  };
}

function explain(error: unknown): string {
  if (error instanceof UnreadablePhoto) return error.message;
  if (error instanceof ApiError) return error.detail ?? "Couldn't upload that. Remove it and try again.";
  return "Couldn't reach Recoup. Remove it and try again.";
}
