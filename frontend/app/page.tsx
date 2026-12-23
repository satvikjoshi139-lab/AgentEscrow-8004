"use client";

import { useCallback, useEffect, useState } from "react";
import { BountyTable } from "@/components/BountyTable";
import { CreateBountyForm } from "@/components/CreateBountyForm";
import {
  USE_MOCK,
  fetchBounties,
  getBountiesWebSocketUrl,
  mapBackendBounty,
} from "@/lib/api";
import { MOCK_BOUNTIES, type MockBounty } from "@/lib/mock";

export default function HomePage() {
  const [bounties, setBounties] = useState<MockBounty[]>(
    USE_MOCK ? MOCK_BOUNTIES : []
  );
  const [loading, setLoading] = useState(!USE_MOCK);
  const [error, setError] = useState<string | null>(null);

  const loadBounties = useCallback(async () => {
    try {
      setError(null);
      const data = await fetchBounties();
      setBounties(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load bounties");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadBounties();
    if (USE_MOCK) return;

    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(getBountiesWebSocketUrl());
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg?.type === "bounty_updated" && msg?.bounty) {
            const updated = mapBackendBounty(msg.bounty);
            setBounties((prev) => {
              const filtered = prev.filter(
                (b) => b.request_hash !== updated.request_hash
              );
              return [updated, ...filtered];
            });
          }
        } catch {
          // ignore malformed ws frame
        }
      };
    } catch {
      // ignore ws connection errors in offline/dev mode
    }

    return () => {
      ws?.close();
    };
  }, [loadBounties]);

  return (
    <div className="space-y-8">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">
            Verification Bounties
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Optimistic Groq re-execution escrow anchored to ERC-8004 on Base Sepolia (84532).
          </p>
        </div>
        <span className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-300">
          {USE_MOCK ? "Mock mode" : "Live API"} · {bounties.length} bounties
        </span>
      </section>

      <CreateBountyForm onCreated={loadBounties} />

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-100">
            Active & Settled Bounties
          </h2>
          {!USE_MOCK ? (
            <button
              type="button"
              onClick={loadBounties}
              className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
            >
              Refresh
            </button>
          ) : null}
        </div>

        {error ? (
          <div className="rounded-xl border border-amber-800/60 bg-amber-950/30 p-4 text-xs text-amber-200">
            Backend unavailable ({error}). Start the API or set{" "}
            <code className="font-mono">NEXT_PUBLIC_USE_MOCK=true</code> for offline dev.
          </div>
        ) : null}

        {loading ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
            Loading bounties from backend...
          </div>
        ) : bounties.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
            No bounties indexed yet. Create one above to trigger verification.
          </div>
        ) : (
          <BountyTable bounties={bounties} />
        )}
      </section>
    </div>
  );
}
