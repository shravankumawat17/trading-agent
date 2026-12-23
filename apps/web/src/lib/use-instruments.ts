"use client";

import { useEffect, useState } from "react";
import { DEMO_INSTRUMENTS, type DemoInstrumentMeta } from "./demo-fixtures";
import { useWorkspace } from "./workspace-context";

/** Backend identities in integrated mode. Missing market/research fields stay unavailable. */
export function useInstrumentsState() {
  const { mode } = useWorkspace();
  const [items, setItems] = useState<DemoInstrumentMeta[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (mode === "demo") {
      setItems(DEMO_INSTRUMENTS);
      setLoading(false);
      setError(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    setItems([]);
    fetch("/api/v1/instruments", { cache: "no-store" })
      .then(async (res) => {
        if (!res.ok) {
          let detail = `HTTP ${res.status}`;
          try {
            const body = (await res.json()) as { message?: string };
            if (body?.message) detail = body.message;
          } catch {
            // Keep HTTP status message
          }
          throw new Error(detail);
        }
        const body = (await res.json()) as { items?: Array<Partial<DemoInstrumentMeta>> };
        if (active) {
          setItems(
            (body.items ?? []).map((row) => ({
              ...(row as DemoInstrumentMeta),
              latest_price_inr: row.latest_price_inr ?? "",
              sector: row.sector ?? "Sector unavailable",
              change_label: row.change_label ?? "Change unavailable",
              change_dir: row.change_dir ?? "flat",
              metrics: row.metrics ?? [],
              thesis: row.thesis ?? "Open a research report to inspect verified findings.",
              risks: row.risks ?? [],
              catalysts: row.catalysts ?? [],
              invalidation: row.invalidation ?? "Not supplied",
              unit_label: row.unit_label ?? "Unit",
              lot_size: row.lot_size ?? "1",
            })),
          );
        }
      })
      .catch((err) => {
        if (active) {
          setItems([]);
          setError(err instanceof Error ? err.message : "Instrument catalog unavailable");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [mode]);

  return { items, loading, error };
}

export function useInstruments() {
  return useInstrumentsState().items;
}
