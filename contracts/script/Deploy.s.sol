// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Script, console2} from "forge-std/Script.sol";
import {AgentEscrow} from "../src/AgentEscrow.sol";
import {OptimisticValidationAdapter} from "../src/OptimisticValidationAdapter.sol";
import {MockValidationRegistry} from "../test/MockValidationRegistry.sol";

/// @notice Deployment script for Base Sepolia (chain ID 84532) or local Anvil.
contract DeployScript is Script {
    /// @notice Real Base Sepolia ERC-8004 ValidationRegistry EIP-1967 proxy (not Eth Sepolia 0x8004CB39...).
    address public constant BASE_SEPOLIA_VALIDATION_REGISTRY =
        0x8004C269D0A5647E51E121FeB226200ECE932d55;

    function run() external {
        require(block.chainid == 84532 || block.chainid == 31337, "Testnet/local only");

        bool useMock = vm.envOr("USE_MOCK_REGISTRY", false);
        address registry = vm.envOr("VALIDATION_REGISTRY_ADDRESS", BASE_SEPOLIA_VALIDATION_REGISTRY);
        uint256 deployerKey = vm.envUint("PRIVATE_KEY");

        vm.startBroadcast(deployerKey);
        if (useMock) {
            MockValidationRegistry mockReg = new MockValidationRegistry();
            registry = address(mockReg);
            console2.log("FALLBACK MOCK REGISTRY deployed at:", registry);
        } else {
            console2.log("Using ValidationRegistry at:", registry);
        }
        AgentEscrow escrow = new AgentEscrow(registry);
        OptimisticValidationAdapter adapter = new OptimisticValidationAdapter(registry);
        vm.stopBroadcast();

        console2.log("AgentEscrow deployed at:", address(escrow));
        console2.log("OptimisticValidationAdapter deployed at:", address(adapter));
    }
}
