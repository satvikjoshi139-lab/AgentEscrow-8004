import { formatEther } from "viem";
import {
  MOCK_BOUNTIES,
  getMockBountyByHash,
  type BountyStatus,
  type MockBounty,
} from "@/lib/mock";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "true";

interface BackendBountyRow {
  request_hash: string;
  requester: string;
  agent: string;
  reward_wei: string;
  deadline?: number;
  deadline_v?: number;
  status: string;
  prompt?: string | null;
  output_hash?: string | null;
  verdict_hash?: string | null;
  patch_hash?: string | null;
  score?: number | null;
  tx_hash?: string | null;
  tx_hashes?: string[] | null;
  created_at?: string | number | null;
}

export interface UnsignedTxPayload {
  to: `0x${string}`;
  data: `0x${string}`;
  value: string;
  chainId: number;
}

export interface CreateBountyTxResponse {
  request_hash: string;
  unsigned_tx: UnsignedTxPayload;
}

function normalizeStatus(status: string): BountyStatus {
  const upper = status.toUpperCase();
  if (
    upper === "PENDING" ||
    upper === "VERIFIED" ||
    upper === "FINALIZED" ||
    upper === "SLASHED"
  ) {
    return upper;
  }
  return "PENDING";
}

export function mapBackendBounty(row: BackendBountyRow): MockBounty {
  let rewardEth = "0";
  try {
    rewardEth = formatEther(BigInt(row.reward_wei || "0"));
  } catch {
    rewardEth = "0";
  }

  const normStatus = normalizeStatus(row.status);
  const resolvedOutputHash =
    row.output_hash ?? row.verdict_hash ?? row.patch_hash ?? null;
  const resolvedTxHash =
    row.tx_hash ??
    (Array.isArray(row.tx_hashes) && row.tx_hashes.length > 0
      ? row.tx_hashes[row.tx_hashes.length - 1]
      : null);
  const createdIso =
    typeof row.created_at === "number"
      ? new Date(row.created_at * 1000).toISOString()
      : row.created_at || new Date().toISOString();

  return {
    request_hash: row.request_hash,
    prompt: row.prompt || `Deterministic verification ${row.request_hash}`,
    requester: row.requester,
    agent: row.agent,
    reward_wei: row.reward_wei,
    reward_eth: rewardEth,
    deadline: Number(row.deadline ?? row.deadline_v ?? 0),
    status: normStatus,
    score: row.score ?? null,
    output_hash: resolvedOutputHash,
    tx_hash: resolvedTxHash,
    gas_used:
      normStatus === "FINALIZED"
        ? 564405
        : normStatus === "SLASHED"
          ? 354116
          : normStatus === "VERIFIED"
            ? 466469
            : 181164,
    latency_s: row.score !== null && row.score !== undefined ? 1.5 : null,
    created_at: createdIso,
  };
}

export async function fetchBounties(): Promise<MockBounty[]> {
  if (USE_MOCK) {
    return MOCK_BOUNTIES;
  }

  const res = await fetch(`${API_URL}/bounties-v2`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to fetch bounties: HTTP ${res.status}`);
  }
  const rows: BackendBountyRow[] = await res.json();
  return rows.map(mapBackendBounty);
}

export async function fetchBountyByHash(
  hash: string
): Promise<MockBounty | null> {
  if (USE_MOCK) {
    return getMockBountyByHash(hash) ?? null;
  }

  const res = await fetch(`${API_URL}/bounties-v2/${hash}`, { cache: "no-store" });
  if (res.status === 404) {
    return null;
  }
  if (!res.ok) {
    throw new Error(`Failed to fetch bounty ${hash}: HTTP ${res.status}`);
  }
  const row: BackendBountyRow = await res.json();
  return mapBackendBounty(row);
}

export async function requestCreateBountyTx(payload: {
  prompt: string;
  agent: string;
  reward_wei: string;
  requester?: string;
}): Promise<CreateBountyTxResponse> {
  const res = await fetch(`${API_URL}/bounties`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      prompt: payload.prompt,
      agent: payload.agent,
      reward_wei: Number(payload.reward_wei),
      requester: payload.requester,
    }),
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(`Backend /bounties failed (${res.status}): ${errText}`);
  }
  return res.json();
}

export function getBountiesWebSocketUrl(): string {
  const base = API_URL.replace(/^http:/, "ws:").replace(/^https:/, "wss:");
  return `${base}/ws/bounties`;
}
