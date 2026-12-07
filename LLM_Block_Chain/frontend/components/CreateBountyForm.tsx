"use client";

import { useState } from "react";
import { parseEther } from "viem";
import {
  useAccount,
  useSendTransaction,
  useSwitchChain,
  useWaitForTransactionReceipt,
} from "wagmi";
import { USE_MOCK, requestCreateBountyTx } from "@/lib/api";
import { BASE_SEPOLIA_CHAIN_ID, BASESCAN_SEPOLIA_BASE_URL } from "@/lib/mock";

export function CreateBountyForm({
  onCreated,
}: {
  onCreated?: () => void;
}) {
  const [prompt, setPrompt] = useState("");
  const [agentAddress, setAgentAddress] = useState(
    "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC"
  );
  const [rewardEth, setRewardEth] = useState("0.01");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [requestHash, setRequestHash] = useState<string | null>(null);

  const { address, isConnected, chainId } = useAccount();
  const { switchChainAsync } = useSwitchChain();
  const {
    data: txHash,
    isPending: isSending,
    sendTransactionAsync,
  } = useSendTransaction();
  const { isLoading: isConfirming, isSuccess: isConfirmed } =
    useWaitForTransactionReceipt({ hash: txHash });

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (USE_MOCK) return;

    setErrorMsg(null);
    setStatusMsg(null);

    if (!prompt.trim()) {
      setErrorMsg("Please enter a deterministic prompt.");
      return;
    }
    if (!isConnected || !address) {
      setErrorMsg("Connect your Base Sepolia wallet first.");
      return;
    }

    try {
      if (chainId !== BASE_SEPOLIA_CHAIN_ID && switchChainAsync) {
        await switchChainAsync({ chainId: BASE_SEPOLIA_CHAIN_ID });
      }

      const rewardWei = parseEther(rewardEth).toString();
      setStatusMsg("Building unsigned AgentEscrow.createBounty transaction...");
      const built = await requestCreateBountyTx({
        prompt: prompt.trim(),
        agent: agentAddress.trim(),
        reward_wei: rewardWei,
        requester: address,
      });

      setRequestHash(built.request_hash);
      setStatusMsg("Awaiting wallet signature for AgentEscrow.createBounty...");
      await sendTransactionAsync({
        to: built.unsigned_tx.to,
        data: built.unsigned_tx.data,
        value: BigInt(built.unsigned_tx.value),
        chainId: BASE_SEPOLIA_CHAIN_ID,
      });

      setStatusMsg("Transaction submitted to Base Sepolia.");
      setPrompt("");
      onCreated?.();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Transaction failed");
      setStatusMsg(null);
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4"
    >
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold text-slate-100">Create Bounty</h2>
        <span
          className={`rounded px-2 py-0.5 text-xs ${
            USE_MOCK
              ? "bg-slate-800 text-slate-400"
              : "bg-indigo-950/70 text-indigo-300 border border-indigo-700/50"
          }`}
        >
          {USE_MOCK ? "Offline Mock Mode" : "Live Base Sepolia (wagmi)"}
        </span>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <div className="md:col-span-3">
          <label className="block text-xs font-medium text-slate-400 mb-1">
            Deterministic Prompt
          </label>
          <input
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="e.g. Verify deterministic arithmetic proof: 17 * 29 + 11 = 504"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div className="md:col-span-2">
          <label className="block text-xs font-medium text-slate-400 mb-1">
            Assigned Agent Address
          </label>
          <input
            type="text"
            value={agentAddress}
            onChange={(e) => setAgentAddress(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm font-mono text-slate-100 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1">
            Escrow Reward (Base Sepolia ETH)
          </label>
          <input
            type="number"
            step="0.001"
            min="0.001"
            value={rewardEth}
            onChange={(e) => setRewardEth(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm font-mono text-slate-100 focus:border-indigo-500 focus:outline-none"
          />
        </div>
      </div>

      {errorMsg ? (
        <p className="rounded-lg border border-rose-800/60 bg-rose-950/40 px-3 py-2 text-xs text-rose-300">
          {errorMsg}
        </p>
      ) : null}

      {statusMsg || txHash ? (
        <div className="rounded-lg border border-sky-800/60 bg-sky-950/30 px-3 py-2 text-xs text-sky-200 space-y-1">
          {statusMsg ? <p>{statusMsg}</p> : null}
          {requestHash ? (
            <p className="font-mono break-all">requestHash: {requestHash}</p>
          ) : null}
          {txHash ? (
            <p className="font-mono break-all">
              tx:{" "}
              <a
                href={`${BASESCAN_SEPOLIA_BASE_URL}/tx/${txHash}`}
                target="_blank"
                rel="noopener noreferrer"
                className="underline text-indigo-300"
              >
                {txHash}
              </a>{" "}
              {isConfirming
                ? "(confirming...)"
                : isConfirmed
                  ? "(confirmed)"
                  : ""}
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="flex items-center justify-between pt-1">
        <p className="text-xs text-slate-400">
          24-hour optimistic challenge window on Base Sepolia (84532).
        </p>
        <button
          type="submit"
          disabled={USE_MOCK || isSending || isConfirming}
          className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
            USE_MOCK
              ? "cursor-not-allowed bg-slate-700 text-slate-300 opacity-70"
              : "bg-indigo-600 text-white hover:bg-indigo-500 disabled:opacity-50"
          }`}
        >
          {USE_MOCK
            ? "Submit Bounty (Mock Mode)"
            : isSending
              ? "Signing..."
              : isConfirming
                ? "Confirming..."
                : "Create & Fund Bounty"}
        </button>
      </div>
    </form>
  );
}
