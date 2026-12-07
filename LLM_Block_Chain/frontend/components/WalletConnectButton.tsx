"use client";

import { injected, useAccount, useConnect, useDisconnect } from "wagmi";
import { BASE_SEPOLIA_CHAIN_ID } from "@/lib/mock";

function shorten(addr: string) {
  return `${addr.slice(0, 6)}...${addr.slice(-4)}`;
}

export function WalletConnectButton() {
  const { address, isConnected, chainId } = useAccount();
  const { connect, isPending } = useConnect();
  const { disconnect } = useDisconnect();

  if (isConnected && address) {
    const wrongNetwork = chainId !== BASE_SEPOLIA_CHAIN_ID;
    return (
      <div className="flex items-center gap-2">
        <span
          className={`rounded-full px-2.5 py-1 text-xs font-medium ${
            wrongNetwork
              ? "bg-amber-950/70 text-amber-300 border border-amber-700/60"
              : "bg-emerald-950/70 text-emerald-300 border border-emerald-700/60"
          }`}
        >
          {wrongNetwork ? `Chain ${chainId}` : "Base Sepolia (84532)"}
        </span>
        <button
          type="button"
          onClick={() => disconnect()}
          className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-sm font-mono text-slate-100 hover:bg-slate-700 transition"
        >
          {shorten(address)} · Disconnect
        </button>
      </div>
    );
  }

  return (
    <button
      type="button"
      disabled={isPending}
      onClick={() => connect({ connector: injected(), chainId: BASE_SEPOLIA_CHAIN_ID })}
      className="rounded-lg bg-indigo-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50 transition"
    >
      {isPending ? "Connecting..." : "Connect Wallet"}
    </button>
  );
}
