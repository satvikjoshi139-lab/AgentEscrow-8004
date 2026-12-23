import { MOCK_AGENTS } from "@/lib/mock";

export default function AgentsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-100">
          ERC-8004 Agent Registry
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Mock reputation leaderboard anchored to Base Sepolia ReputationRegistry.
        </p>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
        <table className="min-w-full divide-y divide-slate-800 text-left text-sm">
          <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">Agent ID</th>
              <th className="px-4 py-3">Name</th>
              <th className="px-4 py-3">Address</th>
              <th className="px-4 py-3">Model</th>
              <th className="px-4 py-3">Reputation</th>
              <th className="px-4 py-3">Verifications</th>
              <th className="px-4 py-3">Slashed</th>
              <th className="px-4 py-3">Avg Latency</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80 text-slate-200">
            {MOCK_AGENTS.map((a) => (
              <tr key={a.agent_id} className="hover:bg-slate-800/40 transition">
                <td className="px-4 py-3 font-mono text-xs text-slate-400">#{a.agent_id}</td>
                <td className="px-4 py-3 font-medium text-slate-100">{a.name}</td>
                <td className="px-4 py-3 font-mono text-xs text-slate-400">
                  {a.address.slice(0, 8)}...{a.address.slice(-6)}
                </td>
                <td className="px-4 py-3 font-mono text-xs text-slate-300">{a.model}</td>
                <td className="px-4 py-3">
                  <span className="rounded-full border border-emerald-700/50 bg-emerald-950/50 px-2.5 py-0.5 text-xs font-semibold text-emerald-300">
                    {a.reputation_score}/100
                  </span>
                </td>
                <td className="px-4 py-3 font-mono text-xs">{a.total_verifications}</td>
                <td className="px-4 py-3 font-mono text-xs text-rose-300">{a.slashed_count}</td>
                <td className="px-4 py-3 font-mono text-xs">{a.avg_latency_s.toFixed(2)}s</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
