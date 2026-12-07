import Link from "next/link";
import { StatusBadge } from "@/components/StatusBadge";
import type { MockBounty } from "@/lib/mock";

function shortHash(val: string) {
  return `${val.slice(0, 10)}...${val.slice(-6)}`;
}

export function BountyTable({ bounties }: { bounties: MockBounty[] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
      <table className="min-w-full divide-y divide-slate-800 text-left text-sm">
        <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
          <tr>
            <th className="px-4 py-3">Request Hash</th>
            <th className="px-4 py-3">Prompt</th>
            <th className="px-4 py-3">Agent</th>
            <th className="px-4 py-3">Reward</th>
            <th className="px-4 py-3">Score</th>
            <th className="px-4 py-3">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/80 text-slate-200">
          {bounties.map((b) => (
            <tr key={b.request_hash} className="hover:bg-slate-800/40 transition">
              <td className="px-4 py-3 font-mono text-xs">
                <Link
                  href={`/bounty/${b.request_hash}`}
                  className="text-indigo-400 hover:text-indigo-300 underline underline-offset-2"
                >
                  {shortHash(b.request_hash)}
                </Link>
              </td>
              <td className="max-w-xs truncate px-4 py-3 text-slate-300">{b.prompt}</td>
              <td className="px-4 py-3 font-mono text-xs text-slate-400">
                {shortHash(b.agent)}
              </td>
              <td className="px-4 py-3 font-mono text-xs">{b.reward_eth} ETH</td>
              <td className="px-4 py-3 font-mono text-xs">
                {b.score !== null ? `${b.score}/100` : "—"}
              </td>
              <td className="px-4 py-3">
                <StatusBadge status={b.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
