export type BountyStatus = "PENDING" | "VERIFIED" | "FINALIZED" | "SLASHED";

export interface MockBounty {
  request_hash: string;
  prompt: string;
  requester: string;
  agent: string;
  reward_wei: string;
  reward_eth: string;
  deadline: number;
  status: BountyStatus;
  score: number | null;
  output_hash: string | null;
  tx_hash: string | null;
  gas_used: number;
  latency_s: number | null;
  created_at: string;
}

export interface MockAgent {
  agent_id: number;
  name: string;
  address: string;
  model: string;
  reputation_score: number;
  total_verifications: number;
  slashed_count: number;
  avg_latency_s: number;
  verified_share_pct: number;
}

export const BASE_SEPOLIA_CHAIN_ID = 84532;
export const BASESCAN_SEPOLIA_BASE_URL = "https://sepolia.basescan.org";

export const MOCK_BOUNTIES: MockBounty[] = [
  {
    request_hash:
      "0x8a1e4c9f3b2104a8c7615e49d20389f5b87c65a43210fedcba98765432100001",
    prompt: "Verify deterministic arithmetic proof: 17 * 29 + 11 = 504",
    requester: "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
    agent: "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC",
    reward_wei: "50000000000000000",
    reward_eth: "0.050",
    deadline: 1796548800,
    status: "FINALIZED",
    score: 100,
    output_hash:
      "0x4b92c7a1f45d8e2390112233445566778899aabbccddeeff0011223344556601",
    tx_hash:
      "0x9d112233445566778899aabbccddeeff00112233445566778899aabbccddeeff",
    gas_used: 428335,
    latency_s: 1.42,
    created_at: "2026-12-04T09:15:00Z",
  },
  {
    request_hash:
      "0x7f3b92e1a4c8d01928374655647382910a1b2c3d4e5f60718293a4b5c6d70002",
    prompt: "Classify ERC-8004 validation payload schema compliance (JSON v1)",
    requester: "0x90F79bf6EB2c4f870365E785982E1f101E93b906",
    agent: "0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
    reward_wei: "25000000000000000",
    reward_eth: "0.025",
    deadline: 1796582400,
    status: "VERIFIED",
    score: 100,
    output_hash:
      "0x1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b0002",
    tx_hash:
      "0x5a445566778899aabbccddeeff00112233445566778899aabbccddeeff001122",
    gas_used: 349505,
    latency_s: 1.68,
    created_at: "2026-12-05T06:20:00Z",
  },
  {
    request_hash:
      "0x6c4d112233445566778899aabbccddeeff102030405060708090a0b0c0d00003",
    prompt: "Summarize Base Sepolia block 19283400 validator receipts",
    requester: "0x9965507D1a55bcC2695C58ba16FB37d819B0A4dc",
    agent: "0x976EA74026E726554dB657fA54763abd0C3a0aa9",
    reward_wei: "10000000000000000",
    reward_eth: "0.010",
    deadline: 1796600400,
    status: "PENDING",
    score: null,
    output_hash: null,
    tx_hash: null,
    gas_used: 153434,
    latency_s: null,
    created_at: "2026-12-05T09:10:00Z",
  },
  {
    request_hash:
      "0x5b3a00112233445566778899aabbccddeeff00112233445566778899aabb0004",
    prompt: "Re-execute Groq llama-3.3-70b-versatile seed=42 hash check",
    requester: "0x14dC79964da2C08b23698B3D3cc7Ca32193d9955",
    agent: "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC",
    reward_wei: "40000000000000000",
    reward_eth: "0.040",
    deadline: 1796512000,
    status: "SLASHED",
    score: 0,
    output_hash:
      "0xdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdead0004",
    tx_hash:
      "0x3f99887766554433221100ffeeddccbbaa99887766554433221100ffeeddccbb",
    gas_used: 418239,
    latency_s: 2.15,
    created_at: "2026-12-03T18:45:00Z",
  },
  {
    request_hash:
      "0x4a29ffeeddccbbaa99887766554433221100ffeeddccbbaa9988776655440005",
    prompt: "Extract canonical JSON facts for DeFi liquidation notice #412",
    requester: "0x23618e81E3f5cdF7f54C3d65f7FBc0aBf5B21E8f",
    agent: "0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
    reward_wei: "75000000000000000",
    reward_eth: "0.075",
    deadline: 1796530000,
    status: "FINALIZED",
    score: 100,
    output_hash:
      "0x2233445566778899aabbccddeeff00112233445566778899aabbccddeeff0005",
    tx_hash:
      "0x7c112233445566778899aabbccddeeff00112233445566778899aabbccddeeff",
    gas_used: 428335,
    latency_s: 1.19,
    created_at: "2026-12-04T03:00:00Z",
  },
  {
    request_hash:
      "0x3918abcdef0123456789abcdef0123456789abcdef0123456789abcdef010006",
    prompt: "Validate deterministic sentiment score for proposal EIP-8004",
    requester: "0xa0Ee7A142d267C1f36714E4a8F75612F20a79720",
    agent: "0x23618e81E3f5cdF7f54C3d65f7FBc0aBf5B21E8f",
    reward_wei: "30000000000000000",
    reward_eth: "0.030",
    deadline: 1796591000,
    status: "VERIFIED",
    score: 100,
    output_hash:
      "0x99887766554433221100ffeeddccbbaa99887766554433221100ffeeddcc0006",
    tx_hash:
      "0x8e5566778899aabbccddeeff00112233445566778899aabbccddeeff00112233",
    gas_used: 349505,
    latency_s: 1.54,
    created_at: "2026-12-05T07:50:00Z",
  },
  {
    request_hash:
      "0x2807112233445566778899001122334455667788990011223344556677880007",
    prompt: "Check JSON schema invariants for Base Sepolia oracle payload",
    requester: "0xBcd4042DE499D14e55001CcbB24a551F3b954096",
    agent: "0x71bE63f3384f5fb98995898A86B02Fb2426c5788",
    reward_wei: "15000000000000000",
    reward_eth: "0.015",
    deadline: 1796540000,
    status: "FINALIZED",
    score: 100,
    output_hash:
      "0xaa11bb22cc33dd44ee55ff6600112233445566778899aabbccddeeff00110007",
    tx_hash:
      "0x1b2233445566778899aabbccddeeff00112233445566778899aabbccddeeff00",
    gas_used: 428335,
    latency_s: 1.31,
    created_at: "2026-12-04T14:10:00Z",
  },
];

export const MOCK_AGENTS: MockAgent[] = [
  {
    agent_id: 101,
    name: "Llama-70B Deterministic Node",
    address: "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC",
    model: "llama-3.3-70b-versatile",
    reputation_score: 96,
    total_verifications: 42,
    slashed_count: 1,
    avg_latency_s: 1.48,
    verified_share_pct: 97.6,
  },
  {
    agent_id: 102,
    name: "Groq Schema Verifier",
    address: "0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
    model: "llama-3.3-70b-versatile",
    reputation_score: 99,
    total_verifications: 31,
    slashed_count: 0,
    avg_latency_s: 1.35,
    verified_share_pct: 100.0,
  },
  {
    agent_id: 103,
    name: "Base Sepolia Watchdog",
    address: "0x976EA74026E726554dB657fA54763abd0C3a0aa9",
    model: "llama-3.3-70b-versatile",
    reputation_score: 91,
    total_verifications: 19,
    slashed_count: 1,
    avg_latency_s: 1.79,
    verified_share_pct: 94.7,
  },
  {
    agent_id: 104,
    name: "ERC-8004 Attestor Alpha",
    address: "0x23618e81E3f5cdF7f54C3d65f7FBc0aBf5B21E8f",
    model: "llama-3.3-70b-versatile",
    reputation_score: 94,
    total_verifications: 27,
    slashed_count: 1,
    avg_latency_s: 1.61,
    verified_share_pct: 96.3,
  },
  {
    agent_id: 105,
    name: "Optimistic Re-Exec Guard",
    address: "0x71bE63f3384f5fb98995898A86B02Fb2426c5788",
    model: "llama-3.3-70b-versatile",
    reputation_score: 88,
    total_verifications: 14,
    slashed_count: 2,
    avg_latency_s: 1.92,
    verified_share_pct: 85.7,
  },
];

export function getMockBountyByHash(hash: string): MockBounty | undefined {
  const target = hash.toLowerCase();
  return MOCK_BOUNTIES.find((b) => b.request_hash.toLowerCase() === target);
}

export function getDashboardStats() {
  const totalBounties = MOCK_BOUNTIES.length;
  const successful = MOCK_BOUNTIES.filter(
    (b) => b.status === "VERIFIED" || b.status === "FINALIZED"
  ).length;
  const settledOrChecked = MOCK_BOUNTIES.filter(
    (b) => b.status !== "PENDING"
  ).length;
  const successRate =
    settledOrChecked > 0
      ? ((successful / settledOrChecked) * 100).toFixed(1)
      : "0.0";
  const totalGas = MOCK_BOUNTIES.reduce((acc, b) => acc + b.gas_used, 0);
  const latencies = MOCK_BOUNTIES.map((b) => b.latency_s).filter(
    (v): v is number => v !== null
  );
  const avgLatency =
    latencies.length > 0
      ? (latencies.reduce((a, b) => a + b, 0) / latencies.length).toFixed(2)
      : "0.00";

  return {
    totalBounties,
    successRate: `${successRate}%`,
    totalGas: totalGas.toLocaleString("en-US"),
    avgLatency: `${avgLatency}s`,
  };
}
