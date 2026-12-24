"use client";

import { useCallback, useEffect, useState } from "react";
import { DEMO_INSTRUMENTS, type DemoInstrumentMeta } from "./demo-fixtures";
import { useWorkspace } from "./workspace-context";

export type PaginatedInstrumentItem = DemoInstrumentMeta & {
  symbol?: string;
  quote_status?: string;
  as_of?: string | null;
  evidence_id?: string | null;
  source_id?: string | null;
};

export interface PaginatedInstrumentsState {
  items: PaginatedInstrumentItem[];
  total: number;
  page: number;
  totalPages: number;
  loading: boolean;
  error: string | null;
}

/**
 * Fetches paginated Indian stocks + live Upstox quotes in integrated mode,
 * or returns synthetic fixtures in Demo mode.
 */
export function usePaginatedInstruments(options?: {
  q?: string;
  exchange?: string;
  assetType?: string;
  page?: number;
  pageSize?: number;
  withQuotes?: boolean;
}): PaginatedInstrumentsState {
  const { mode } = useWorkspace();
  const q = options?.q ?? "";
  const exchange = options?.exchange ?? "all";
  const assetType = options?.assetType ?? "all";
  const page = options?.page ?? 1;
  const pageSize = options?.pageSize ?? 50;
  const withQuotes = options?.withQuotes ?? true;

  const [state, setState] = useState<PaginatedInstrumentsState>({
    items: [],
    total: 0,
    page: 1,
    totalPages: 1,
    loading: true,
    error: null,
  });

  const load = useCallback(() => {
    if (mode === "checking") return () => {};
    if (mode === "demo") {
      const ql = q.trim().toLowerCase();
      const filtered = DEMO_INSTRUMENTS.filter(
        (i) =>
          (assetType === "all" || i.asset_type === assetType) &&
          (!ql || i.instrument_id.toLowerCase().includes(ql) || i.name.toLowerCase().includes(ql)),
      );
      setState({
        items: filtered,
        total: filtered.length,
        page: 1,
        totalPages: 1,
        loading: false,
        error: null,
      });
      return () => {};
    }

    const controller = new AbortController();
    let active = true;
    setState((prev) => ({ ...prev, loading: true, error: null }));

    const params = new URLSearchParams({
      paginate: "1",
      page: String(page),
      page_size: String(pageSize),
      with_quotes: withQuotes ? "1" : "0",
      exchange,
      asset_type: assetType,
    });
    if (q.trim()) params.set("q", q.trim());

    fetch(`/api/v1/instruments?${params.toString()}`, {
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (res) => {
        if (!res.ok) {
          let detail = `HTTP ${res.status}`;
          try {
            const body = (await res.json()) as { message?: string };
            if (body?.message) detail = body.message;
          } catch {
            // Keep HTTP status
          }
          throw new Error(detail);
        }
        const body = (await res.json()) as {
          items?: Array<Partial<DemoInstrumentMeta>>;
          total?: number;
          page?: number;
          total_pages?: number;
        };
        if (!active) return;
        const mapped = (body.items ?? []).map((row) => ({
          ...(row as DemoInstrumentMeta),
          latest_price_inr: row.latest_price_inr ?? "",
          sector: row.sector ?? "NSE / BSE Cash",
          change_label: row.change_label ?? "—",
          change_dir: row.change_dir ?? "flat",
          metrics: row.metrics ?? [],
          thesis: row.thesis ?? "Ask AI or open chart to inspect historical performance.",
          risks: row.risks ?? [],
          catalysts: row.catalysts ?? [],
          invalidation: row.invalidation ?? "Not supplied",
          unit_label: row.unit_label ?? "Share",
          lot_size: row.lot_size ?? "1",
        }));
        setState({
          items: mapped,
          total: body.total ?? mapped.length,
          page: body.page ?? page,
          totalPages: body.total_pages ?? 1,
          loading: false,
          error: null,
        });
      })
      .catch((err) => {
        if (!active || (err instanceof DOMException && err.name === "AbortError")) return;
        setState({
          items: [],
          total: 0,
          page: 1,
          totalPages: 1,
          loading: false,
          error: err instanceof Error ? err.message : "Instrument catalog unavailable",
        });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [assetType, exchange, mode, page, pageSize, q, withQuotes]);

  useEffect(() => {
    return load();
  }, [load]);

  return state;
}

/** Legacy helper returning the first page of instruments with quotes. */
export function useInstrumentsState() {
  return usePaginatedInstruments({ page: 1, pageSize: 50, withQuotes: true });
}

export function useInstruments() {
  return useInstrumentsState().items;
}
