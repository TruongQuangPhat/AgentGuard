"use client";

/** The /mandate page body: active mandate, then either the sentence composer or a chip edit. */

import { useEffect, useState } from "react";

import { ActiveMandate, type ActiveMandateState } from "@/components/mandate/active-mandate";
import { defaultMandateApi, type MandateApi } from "@/components/mandate/mandate-api";
import { MandateEditor } from "@/components/mandate/mandate-editor";
import { errorMessage } from "@/components/session-provider";
import type { Mandate, MandateField } from "@/lib/types";

export function MandateWorkspace({
  api = defaultMandateApi,
  now,
}: {
  api?: MandateApi;
  now?: () => Date;
}) {
  const [active, setActive] = useState<ActiveMandateState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [editing, setEditing] = useState<MandateField | null>(null);
  const [composerKey, setComposerKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    api.getActive().then(
      (mandate) => {
        if (!cancelled) setActive({ status: "ready", mandate });
      },
      (error: unknown) => {
        if (!cancelled) setActive({ status: "error", message: errorMessage(error) });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [api, attempt]);

  function retry() {
    setActive({ status: "loading" });
    setAttempt((n) => n + 1);
  }

  function confirmed(mandate: Mandate) {
    setActive({ status: "ready", mandate });
    setEditing(null);
    setComposerKey((n) => n + 1);
  }

  return (
    <div className="grid items-start gap-8 lg:grid-cols-2">
      <ActiveMandate state={active} onEdit={setEditing} onRetry={retry} />
      {editing !== null && active.status === "ready" ? (
        <MandateEditor
          key={`edit-${editing}`}
          api={api}
          now={now}
          initial={active.mandate}
          focusField={editing}
          onConfirmed={confirmed}
          onCancel={() => setEditing(null)}
        />
      ) : (
        <MandateEditor key={`new-${composerKey}`} api={api} now={now} onConfirmed={confirmed} />
      )}
    </div>
  );
}
