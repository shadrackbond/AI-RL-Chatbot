"use client";

import { useEffect, useState } from "react";

import { fetchHealth } from "@/lib/api";

type Connection = "checking" | "online" | "offline";

export function BackendStatus() {
  const [connection, setConnection] = useState<Connection>("checking");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    fetchHealth(controller.signal).then(
      () => {
        if (!controller.signal.aborted) setConnection("online");
      },
      () => {
        if (!controller.signal.aborted) setConnection("offline");
      },
    );

    return () => controller.abort();
  }, [attempt]);

  const message = {
    checking: "Checking connection…",
    online: "Service available",
    offline: "Service unavailable",
  }[connection];

  return (
    <div className="flex flex-wrap items-center gap-3 text-sm">
      <p role="status" className="text-slate-600">
        <span className="font-medium">Service status:</span> {message}
      </p>
      {connection === "offline" ? (
        <button
          type="button"
          className="rounded px-2 py-1 font-medium text-teal-800 underline underline-offset-4 hover:bg-teal-50"
          onClick={() => {
            setConnection("checking");
            setAttempt((previous) => previous + 1);
          }}
        >
          Check again
        </button>
      ) : null}
    </div>
  );
}
