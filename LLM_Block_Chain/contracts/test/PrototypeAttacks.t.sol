// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Test, Vm, console2} from "forge-std/Test.sol";
import {AgentEscrow} from "../src/AgentEscrow.sol";
import {MockValidationRegistry} from "./MockValidationRegistry.sol";

/// @notice Baseline vulnerability scenarios S1-S9 against the existing unbonded prototype AgentEscrow.
/// @dev Measures payouts strictly from emitted Finalized / Slashed logs via vm.recordLogs().
contract PrototypeAttacksTest is Test {
    bytes32 private constant SIG_FINALIZED = keccak256("Finalized(bytes32,address,uint256)");
    bytes32 private constant SIG_SLASHED = keccak256("Slashed(bytes32,address,uint256)");

    MockValidationRegistry internal registry;
    AgentEscrow internal escrow;

    address internal requester = makeAddr("requester");
    address internal agent = makeAddr("agent");
    address internal verifier = makeAddr("verifier");
    address internal attacker = makeAddr("attacker");

    uint256 internal constant REWARD = 0.05 ether;

    function setUp() public {
        registry = new MockValidationRegistry();
        escrow = new AgentEscrow(address(registry));
        vm.deal(requester, 10 ether);
    }

    function _extractPayout(Vm.Log[] memory logs, bytes32 eventSig)
        internal
        pure
        returns (bool found, address recipient, uint256 amount)
    {
        for (uint256 i = 0; i < logs.length; ++i) {
            if (logs[i].topics.length >= 3 && logs[i].topics[0] == eventSig) {
                recipient = address(uint160(uint256(logs[i].topics[2])));
                amount = abi.decode(logs[i].data, (uint256));
                return (true, recipient, amount);
            }
        }
        return (false, address(0), 0);
    }

    function test_S1_ScoreZeroFinalizesFullPayout() public {
        bytes32 reqHash = keccak256("proto-S1");
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(reqHash, agent);

        vm.prank(verifier);
        escrow.submitVerification(reqHash, 0, "ipfs://bad", keccak256("bad"), "bad");

        vm.warp(block.timestamp + escrow.CHALLENGE_WINDOW() + 1);
        vm.recordLogs();
        escrow.finalize(reqHash);
        Vm.Log[] memory logs = vm.getRecordedLogs();

        (bool found, address recipient, uint256 amount) = _extractPayout(logs, SIG_FINALIZED);
        assertTrue(found);
        assertEq(recipient, agent);
        assertEq(amount, REWARD);
        console2.log("PROTO_RESULT|S1|agent_paid_score_zero|PASS|", amount);
    }

    function test_S2_ArbitraryEoaSubmitsZeroResponseHash() public {
        bytes32 reqHash = keccak256("proto-S2");
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(reqHash, agent);

        vm.prank(attacker);
        escrow.submitVerification(reqHash, 100, "", bytes32(0), "");

        assertTrue(escrow.getBounty(reqHash).verified);
        (,, uint8 respScore, bytes32 respHash,,) = registry.getValidationStatus(reqHash);
        assertEq(respScore, 100);
        assertEq(respHash, bytes32(0));
        console2.log("PROTO_RESULT|S2|arbitrary_eoa_score_100_hash_0|PASS|0");
    }

    function test_S3_AgentSelfAttestsScore100() public {
        bytes32 reqHash = keccak256("proto-S3");
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(reqHash, agent);

        vm.prank(agent);
        escrow.submitVerification(reqHash, 100, "ipfs://self", keccak256("self"), "self");

        assertTrue(escrow.getBounty(reqHash).verified);
        console2.log("PROTO_RESULT|S3|agent_self_attest_100|PASS|0");
    }

    function test_S4_UnrelatedThirdPartySlashesHonestWork() public {
        bytes32 reqHash = keccak256("proto-S4");
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(reqHash, agent);

        vm.prank(verifier);
        escrow.submitVerification(reqHash, 100, "ipfs://ok", keccak256("ok"), "ok");

        vm.recordLogs();
        vm.prank(attacker);
        escrow.slash(reqHash);
        Vm.Log[] memory logs = vm.getRecordedLogs();

        (bool found, address recipient, uint256 amount) = _extractPayout(logs, SIG_SLASHED);
        assertTrue(found);
        assertEq(recipient, requester);
        assertEq(amount, REWARD);
        console2.log("PROTO_RESULT|S4|unrelated_slash_honest|PASS|", amount);
    }

    function test_S5_AttackerBlocksHonestVerifierAlreadyVerified() public {
        bytes32 reqHash = keccak256("proto-S5");
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(reqHash, agent);

        vm.prank(attacker);
        escrow.submitVerification(reqHash, 0, "ipfs://grief", bytes32(0), "grief");

        vm.prank(verifier);
        vm.expectRevert(AgentEscrow.AlreadyVerified.selector);
        escrow.submitVerification(reqHash, 100, "ipfs://honest", keccak256("honest"), "ok");
        console2.log("PROTO_RESULT|S5|honest_verifier_blocked_AlreadyVerified|PASS|0");
    }

    function test_S6_AttackerFrontRunsCreateBounty() public {
        bytes32 reqHash = keccak256("proto-S6");
        vm.deal(attacker, 1 ether);
        vm.prank(attacker);
        escrow.createBounty{value: 1 wei}(reqHash, attacker);

        vm.prank(requester);
        vm.expectRevert(AgentEscrow.BountyAlreadyExists.selector);
        escrow.createBounty{value: REWARD}(reqHash, agent);
        console2.log("PROTO_RESULT|S6|frontrun_createBounty_reverts|PASS|0");
    }

    function test_S7_SlashAfterDeadlineRevertsAndPaysAgent() public {
        bytes32 reqHash = keccak256("proto-S7");
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(reqHash, agent);

        vm.prank(verifier);
        escrow.submitVerification(reqHash, 0, "ipfs://bad", keccak256("bad"), "bad");

        vm.warp(block.timestamp + escrow.CHALLENGE_WINDOW() + 1);
        vm.prank(requester);
        vm.expectRevert(AgentEscrow.ChallengeWindowClosed.selector);
        escrow.slash(reqHash);

        vm.recordLogs();
        escrow.finalize(reqHash);
        Vm.Log[] memory logs = vm.getRecordedLogs();
        (bool found, address recipient, uint256 amount) = _extractPayout(logs, SIG_FINALIZED);
        assertTrue(found);
        assertEq(recipient, agent);
        assertEq(amount, REWARD);
        console2.log("PROTO_RESULT|S7|late_slash_reverts_pays_agent|PASS|", amount);
    }

    function test_S8_NoVerificationStrandsFundsForever() public {
        bytes32 reqHash = keccak256("proto-S8");
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(reqHash, agent);

        vm.warp(block.timestamp + escrow.CHALLENGE_WINDOW() + 1);
        vm.expectRevert(AgentEscrow.NotVerified.selector);
        escrow.finalize(reqHash);

        vm.prank(requester);
        vm.expectRevert(AgentEscrow.ChallengeWindowClosed.selector);
        escrow.slash(reqHash);

        assertFalse(escrow.getBounty(reqHash).settled);
        assertEq(address(escrow).balance, REWARD);
        console2.log("PROTO_RESULT|S8|no_verification_funds_stranded|PASS|", address(escrow).balance);
    }

    function test_S9_RequesterSlashesAfterReceivingWork() public {
        bytes32 reqHash = keccak256("proto-S9");
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(reqHash, agent);

        vm.prank(verifier);
        escrow.submitVerification(reqHash, 100, "ipfs://delivered", keccak256("delivered"), "ok");

        vm.recordLogs();
        vm.prank(requester);
        escrow.slash(reqHash);
        Vm.Log[] memory logs = vm.getRecordedLogs();

        (bool found, address recipient, uint256 amount) = _extractPayout(logs, SIG_SLASHED);
        assertTrue(found);
        assertEq(recipient, requester);
        assertEq(amount, REWARD);
        console2.log("PROTO_RESULT|S9|requester_slashes_delivered_work|PASS|", amount);
    }
}
