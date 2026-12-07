"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { StatusBadge } from "@/components/StatusBadge";
import { fetchBountyByHash } from "@/lib/api";
import { BASESCAN_SEPOLIA_BASE_URL, type MockBounty } from "@/lib/mock";

export default function BountyDetailPage() {
  const params = useParams<{ hash: string }>();
  const hash = params?.hash ?? "";

  const [bounty, setBounty] = useState<MockBounty | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!hash) return;
    let cancelled = false;
    setLoading(true);
    fetchBountyByHash(hash)
      .then((res) => {
        if (!cancelled) setBounty(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load bounty");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [hash]);

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-8 text-center text-sm text-slate-400">
        Loading bounty {hash}...
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl border border-rose-800/60 bg-rose-950/30 p-8 text-center space-y-4">
        <h1 className="text-xl font-semibold text-rose-200">Error Loading Bounty</h1>
        <p className="text-xs text-rose-300">{error}</p>
        <Link
          href="/"
          className="inline-block rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
        >
          Back to Bounties
        </Link>
      </div>
    );
  }

  if (!bounty) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-8 text-center space-y-4">
        <h1 className="text-xl font-semibold text-slate-100">Bounty Not Found</h1>
        <p className="font-mono text-xs text-slate-400 break-all">{hash}</p>
        <Link
          href="/"
          className="inline-block rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
        >
          Back to Bounties
        </Link>
      </div>
    );
  }

  const verifiedDone =
    bounty.status === "VERIFIED" ||
    bounty.status === "FINALIZED" ||
    (bounty.status === "SLASHED" && bounty.score !== null);
  const settledDone = bounty.status === "FINALIZED" || bounty.status === "SLASHED";

  const steps = [
    { label: "Created", done: true, detail: `Escrowed ${bounty.reward_eth} ETH` },
    {
      label: "Verified",
      done: verifiedDone,
      detail:
        bounty.score !== null ? `Score ${bounty.score}/100` : "Awaiting agent execution",
    },
    {
      label: bounty.status === "SLASHED" ? "Slashed" : "Finalized",
      done: settledDone,
      detail:
        bounty.status === "SLASHED"
          ? "Requester refunded during challenge window"
          : bounty.status === "FINALIZED"
            ? "Reward released to agent after 24h"
            : "Challenge window open",
    },
  ];

  const explorerHref = bounty.tx_hash
    ? `${BASESCAN_SEPOLIA_BASE_URL}/tx/${bounty.tx_hash}`
    : `${BASESCAN_SEPOLIA_BASE_URL}/address/${bounty.agent}`;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link href="/" className="text-xs text-indigo-400 hover:text-indigo-300">
            ← All Bounties
          </Link>
          <h1 className="mt-1 text-xl font-bold text-slate-100">Bounty Verification Detail</h1>
        </div>
        <StatusBadge status={bounty.status} />
      </div>

      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="text-sm font-semibold text-slate-200 mb-4">Status Timeline</h2>
        <div className="grid gap-4 md:grid-cols-3">
          {steps.map((step, idx) => (
            <div
              key={step.label}
              className={`rounded-lg border p-4 ${
                step.done
                  ? "border-emerald-700/60 bg-emerald-950/20"
                  : "border-slate-800 bg-slate-950/60"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono text-slate-400">Step {idx + 1}</span>
                <span
                  className={`h-2.5 w-2.5 rounded-full ${
                    step.done ? "bg-emerald-400" : "bg-slate-600"
                  }`}
                />
              </div>
              <p className="mt-1 font-semibold text-slate-100">{step.label}</p>
              <p className="mt-1 text-xs text-slate-400">{step.detail}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
        <h2 className="text-sm font-semibold text-slate-200">On-Chain & Inference Metadata</h2>
        <dl className="grid gap-4 sm:grid-cols-2 text-sm">
          <div className="sm:col-span-2">
            <dt className="text-xs text-slate-400">Request Hash</dt>
            <dd className="mt-0.5 font-mono text-xs text-slate-200 break-all">
              {bounty.request_hash}
            </dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-xs text-slate-400">Prompt</dt>
            <dd className="mt-0.5 text-slate-200">{bounty.prompt}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-400">Requester</dt>
            <dd className="mt-0.5 font-mono text-xs text-slate-300 break-all">
              {bounty.requester}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-400">Assigned Agent</dt>
            <dd className="mt-0.5 font-mono text-xs text-slate-300 break-all">
              {bounty.agent}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-400">Verification Score</dt>
            <dd className="mt-0.5 font-mono text-slate-100">
              {bounty.score !== null ? `${bounty.score} / 100` : "Pending"}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-400">Reward</dt>
            <dd className="mt-0.5 font-mono text-slate-100">
              {bounty.reward_eth} ETH ({bounty.reward_wei} wei)
            </dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-xs text-slate-400">Canonical Output Hash</dt>
            <dd className="mt-0.5 font-mono text-xs text-slate-300 break-all">
              {bounty.output_hash ?? "Not yet verified"}
            </dd>
          </div>
        </dl>

        <div className="pt-2">
          <a
            href={explorerHref}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 rounded-lg border border-indigo-600/50 bg-indigo-950/40 px-3.5 py-2 text-xs font-medium text-indigo-300 hover:bg-indigo-900/50 transition"
          >
            View on BaseScan Sepolia ↗
          </a>
        </div>
      </section>
    </div>
  );
}
