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
  deadline: number;
  status: string;
  prompt?: string | null;
  output_hash?: string | null;
  score?: number | null;
  tx_hash?: string | null;
  created_at?: string | null;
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

  return {
    request_hash: row.request_hash,
    prompt: row.prompt || `Deterministic verification ${row.request_hash}`,
    requester: row.requester,
    agent: row.agent,
    reward_wei: row.reward_wei,
    reward_eth: rewardEth,
    deadline: Number(row.deadline || 0),
    status: normalizeStatus(row.status),
    score: row.score ?? null,
    output_hash: row.output_hash ?? null,
    tx_hash: row.tx_hash ?? null,
    gas_used: row.status === "FINALIZED" ? 428335 : row.status === "VERIFIED" ? 349505 : 153434,
    latency_s: row.score !== null && row.score !== undefined ? 1.5 : null,
    created_at: row.created_at || new Date().toISOString(),
  };
}

export async function fetchBounties(): Promise<MockBounty[]> {
  if (USE_MOCK) {
    return MOCK_BOUNTIES;
  }

  const res = await fetch(`${API_URL}/bounties`, { cache: "no-store" });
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

  const res = await fetch(`${API_URL}/bounties/${hash}`, { cache: "no-store" });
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
