"use client";

import { useParams } from "next/navigation";
import { RunReportView } from "@/components/research/RunReportView";

export default function RunPage() {
  const params = useParams<{ sessionId: string; runId: string }>();
  return (
    <RunReportView
      sessionId={decodeURIComponent(params.sessionId)}
      runId={decodeURIComponent(params.runId)}
    />
  );
}
