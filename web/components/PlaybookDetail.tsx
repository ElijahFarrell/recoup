"use client";

import { ChevronLeftIcon, PencilIcon } from "lucide-react";
import { useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useLocalDraft } from "@/hooks/useLocalDraft";
import type { Playbook } from "@/lib/api";
import { STORAGE_KEYS } from "@/lib/constants";
import { PlaybookEditor } from "./PlaybookEditor";
import { PlaybookInstructions } from "./PlaybookInstructions";
import { ResetPlaybookButton } from "./ResetPlaybookButton";

export function PlaybookDetail({ playbook, onBack }: { playbook: Playbook; onBack: () => void }) {
  // Kept when Settings closes halfway, so a stray Escape loses nothing.
  const [draft, setDraft] = useLocalDraft(STORAGE_KEYS.playbookDraft(playbook.case_type));
  const [hasPressedEdit, setHasPressedEdit] = useState(false);
  const isEditing = hasPressedEdit || draft !== "";

  const stopEditing = () => {
    setDraft("");
    setHasPressedEdit(false);
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col items-start gap-1">
        <Button variant="ghost" size="sm" className="mb-2 -ml-2 text-muted-foreground" onClick={onBack}>
          <ChevronLeftIcon />
          Playbooks
        </Button>
        <div className="flex w-full items-center justify-between gap-4">
          <h2 className="text-lg font-medium">{playbook.title}</h2>
          {!isEditing && (
            <div className="flex shrink-0 gap-2">
              {playbook.is_edited && <ResetPlaybookButton caseType={playbook.case_type} />}
              <Button variant="outline" size="sm" onClick={() => setHasPressedEdit(true)}>
                <PencilIcon />
                Edit
              </Button>
            </div>
          )}
        </div>
        <p className="text-pretty text-muted-foreground">{playbook.description}</p>
      </div>
      {playbook.has_newer_default && (
        <Alert>
          <AlertDescription>Recoup&apos;s own version has improved since you changed this one. Reset to use it.</AlertDescription>
        </Alert>
      )}
      {isEditing ? (
        <PlaybookEditor playbook={playbook} draft={draft || playbook.instructions} onChange={setDraft} onDone={stopEditing} />
      ) : (
        <PlaybookInstructions instructions={playbook.instructions} />
      )}
    </div>
  );
}
