"use client";

import { useEffect, useState } from "react";
import { StatCard } from "@/components/StatCard";
import { USE_MOCK, fetchBounties } from "@/lib/api";
import { MOCK_BOUNTIES, type MockBounty } from "@/lib/mock";

export default function DashboardPage() {
  const [bounties, setBounties] = useState<MockBounty[]>(
    USE_MOCK ? MOCK_BOUNTIES : []
  );

  useEffect(() => {
    fetchBounties()
      .then(setBounties)
      .catch(() => {
        if (USE_MOCK) setBounties(MOCK_BOUNTIES);
      });
  }, []);

  const totalBounties = bounties.length;
  const successful = bounties.filter(
    (b) => b.status === "VERIFIED" || b.status === "FINALIZED"
  ).length;
  const settledOrChecked = bounties.filter((b) => b.status !== "PENDING").length;
  const successRate =
    settledOrChecked > 0
      ? `${((successful / settledOrChecked) * 100).toFixed(1)}%`
      : "0.0%";
  const totalGas = bounties
    .reduce((acc, b) => acc + b.gas_used, 0)
    .toLocaleString("en-US");
  const latencies = bounties
    .map((b) => b.latency_s)
    .filter((v): v is number => v !== null);
  const avgLatency =
    latencies.length > 0
      ? `${(latencies.reduce((a, b) => a + b, 0) / latencies.length).toFixed(2)}s`
      : "0.00s";

  const counts = {
    PENDING: bounties.filter((b) => b.status === "PENDING").length,
    VERIFIED: bounties.filter((b) => b.status === "VERIFIED").length,
    FINALIZED: bounties.filter((b) => b.status === "FINALIZED").length,
    SLASHED: bounties.filter((b) => b.status === "SLASHED").length,
  };

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-100">
          Protocol Telemetry Dashboard
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Aggregated optimistic verification metrics across{" "}
          {USE_MOCK ? "mock" : "Base Sepolia Anvil fork (84532)"} bounties.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total Bounties"
          value={totalBounties}
          hint="Across all lifecycle states"
        />
        <StatCard
          label="Success Rate"
          value={successRate}
          hint="Verified + Finalized vs. non-pending"
        />
        <StatCard
          label="Total Gas"
          value={totalGas}
          hint="Cumulative estimated gas units (84532 fork)"
        />
        <StatCard
          label="Avg Latency"
          value={avgLatency}
          hint="Event detection to verification"
        />
      </div>

      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
        <h2 className="text-base font-semibold text-slate-100">Status Breakdown</h2>
        <div className="grid gap-3 sm:grid-cols-4">
          {Object.entries(counts).map(([status, count]) => (
            <div
              key={status}
              className="rounded-lg border border-slate-800 bg-slate-950/60 p-4"
            >
              <p className="text-xs font-mono text-slate-400">{status}</p>
              <p className="mt-1 text-2xl font-semibold text-slate-100">{count}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
