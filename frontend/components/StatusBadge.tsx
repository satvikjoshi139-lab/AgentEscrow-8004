import type { BountyStatus } from "@/lib/mock";

const STATUS_STYLES: Record<BountyStatus, string> = {
  PENDING: "bg-amber-950/60 text-amber-300 border-amber-700/50",
  VERIFIED: "bg-sky-950/60 text-sky-300 border-sky-700/50",
  FINALIZED: "bg-emerald-950/60 text-emerald-300 border-emerald-700/50",
  SLASHED: "bg-rose-950/60 text-rose-300 border-rose-700/50",
};

export function StatusBadge({ status }: { status: BountyStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-wide ${STATUS_STYLES[status]}`}
    >
      {status}
    </span>
  );
}
