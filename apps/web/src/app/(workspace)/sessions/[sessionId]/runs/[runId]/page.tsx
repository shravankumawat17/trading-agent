"use client";

import { useParams } from "next/navigation";
import { RunReportView } from "@/components/research/RunReportView";

export default function RunReportPage() {
  const params = useParams<{ sessionId: string; runId: string }>();
  const sessionId = decodeURIComponent(params.sessionId);
  const runId = decodeURIComponent(params.runId);
  return <RunReportView sessionId={sessionId} runId={runId} />;
}
