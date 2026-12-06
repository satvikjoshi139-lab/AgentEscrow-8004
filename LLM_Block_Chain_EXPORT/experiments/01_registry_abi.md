# Step 1 — Base Sepolia Registry ABI Check (`MEASURED-LIVE`)

- RPC: `https://sepolia.base.org` (`chain_id=84532`)
- `ValidationRegistry` (`0x8004CB39f29c09145F24Ad9dDe2A108C1A2cdfC5`): `cast code` string len = `2` (`0x`), EIP-1967 slot = `0x0000000000000000000000000000000000000000000000000000000000000000`
- `ReputationRegistry` (`0x8004B663056A597Dffe9eCcC1965A193B7388713`): proxy `cast code` len = `262`, EIP-1967 slot = `0x00000000000000000000000016e0fa7f7c56b9a767e34b192b51f921be31da34` → impl `0x16e0fa7f7c56b9a767e34b192b51f921be31da34` (`cast code` len = `20984`)

## Selector Presence in Runtime Bytecode

| Registry | Signature | Selector | Present? |
|---|---|---|---|
| ValidationRegistry | `validationResponse(bytes32,uint8,string,bytes32,string)` | `0x3d659a96` | `False` |
| ValidationRegistry | `getValidationResponse(bytes32)` | `0xc941b161` | `False` |
| ValidationRegistry | `getValidationStatus(bytes32)` | `0xff2febfc` | `False` |
| ValidationRegistry | `validationRequest(address,uint256,string,bytes32)` | `0xaaf400c4` | `False` |
| ReputationRegistry (impl) | `newFeedback(uint256,uint8,string)` | `0x9c35de4e` | `False` |
| ReputationRegistry (impl) | `giveFeedback(uint256,uint8,string)` | `0x655914ab` | `False` |
| ReputationRegistry (impl) | `giveFeedback(uint256,int128,uint8,string,string,string,string,bytes32)` | `0x3c036a7e` | `True` |
| ReputationRegistry (impl) | `getSummary(uint256,address[],string,string)` | `0x81bbba58` | `True` |
| ReputationRegistry (impl) | `readFeedback(uint256,address,uint64)` | `0x232b0810` | `True` |

## Decision
- **REAL REGISTRY INCOMPATIBLE WITH ESCROW ABI** (`0x8004CB39f29c09145F24Ad9dDe2A108C1A2cdfC5` has runtime bytecode `0x`, no deployed contract code at this address on Base Sepolia).
- Fallback for Step 2: Deploy `MockValidationRegistry` on Base Sepolia and label deployment `MOCK REGISTRY ON BASE SEPOLIA`.
- `ReputationRegistry` (`0x8004B663056A597Dffe9eCcC1965A193B7388713`) is an EIP-1967 proxy pointing to `0x16e0fa7f7c56b9a767e34b192b51f921be31da34` with `giveFeedback(uint256,int128,uint8,string,string,string,string,bytes32)` (`0x3c036a7e`) present.
