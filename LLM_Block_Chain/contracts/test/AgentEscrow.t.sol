// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Test, console2} from "forge-std/Test.sol";
import {AgentEscrow} from "../src/AgentEscrow.sol";
import {OptimisticValidationAdapter} from "../src/OptimisticValidationAdapter.sol";
import {
    MockValidationRegistry,
    MockIdentityRegistry,
    MockValidationRegistryWithIdentity,
    RevertingValidationRegistry,
    EmptyReturnRegistry,
    MalformedReturnRegistry
} from "./MockValidationRegistry.sol";
import {IValidationRegistry} from "../src/interfaces/IValidationRegistry.sol";

contract RejectEthReceiver {
    receive() external payable {
        revert("NO_ETH");
    }
}

contract ReentrantReceiver {
    AgentEscrow public escrow;
    bytes32 public targetHash;
    bool public attackFinalize;

    constructor(AgentEscrow _escrow) {
        escrow = _escrow;
    }

    function setTarget(bytes32 _hash, bool _attackFinalize) external {
        targetHash = _hash;
        attackFinalize = _attackFinalize;
    }

    receive() external payable {
        if (attackFinalize) {
            escrow.finalize(targetHash);
        } else {
            escrow.slash(targetHash);
        }
    }
}

contract AgentEscrowTest is Test {
    MockValidationRegistry public registry;
    AgentEscrow public escrow;
    OptimisticValidationAdapter public adapter;

    address public requester = makeAddr("requester");
    address public agent = makeAddr("agent");
    address public challenger = makeAddr("challenger");

    bytes32 public constant REQ_HASH = keccak256("bounty-1");
    bytes32 public constant RESP_HASH = keccak256("canonical-output-1");
    uint256 public constant REWARD = 0.05 ether;

    function setUp() public {
        registry = new MockValidationRegistry();
        escrow = new AgentEscrow(address(registry));
        adapter = new OptimisticValidationAdapter(address(registry));
        vm.deal(requester, 100 ether);
    }

    function test_HappyPath_CreateVerifyFinalize() public {
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(REQ_HASH, agent);

        AgentEscrow.Bounty memory b = escrow.getBounty(REQ_HASH);
        assertEq(b.requester, requester);
        assertEq(b.agent, agent);
        assertEq(b.reward, REWARD);
        assertEq(b.requestHash, REQ_HASH);
        assertEq(b.challengeDeadline, block.timestamp + 24 hours);
        assertFalse(b.settled);
        assertFalse(b.verified);

        vm.prank(agent);
        escrow.submitVerification(REQ_HASH, 100, "ipfs://resp-1", RESP_HASH, "deterministic-match");

        b = escrow.getBounty(REQ_HASH);
        assertTrue(b.verified);
        assertFalse(b.settled);
        assertTrue(adapter.trustSignal(REQ_HASH));

        vm.warp(block.timestamp + 24 hours + 1);
        uint256 agentBalBefore = agent.balance;
        escrow.finalize(REQ_HASH);

        b = escrow.getBounty(REQ_HASH);
        assertTrue(b.settled);
        assertEq(agent.balance, agentBalBefore + REWARD);
        assertEq(address(escrow).balance, 0);
    }

    function test_SlashPath_RefundsRequester() public {
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(REQ_HASH, agent);

        uint256 reqBalBefore = requester.balance;
        vm.prank(challenger);
        escrow.slash(REQ_HASH);

        AgentEscrow.Bounty memory b = escrow.getBounty(REQ_HASH);
        assertTrue(b.settled);
        assertEq(requester.balance, reqBalBefore + REWARD);
        assertEq(address(escrow).balance, 0);
    }

    function test_Revert_FinalizeBeforeDeadline() public {
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(REQ_HASH, agent);

        vm.prank(agent);
        escrow.submitVerification(REQ_HASH, 100, "ipfs://resp", RESP_HASH, "match");

        vm.warp(block.timestamp + 24 hours); // exact boundary is still active
        vm.expectRevert(AgentEscrow.ChallengeWindowActive.selector);
        escrow.finalize(REQ_HASH);
    }

    function test_Revert_DoubleFinalize() public {
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(REQ_HASH, agent);

        vm.prank(agent);
        escrow.submitVerification(REQ_HASH, 100, "ipfs://resp", RESP_HASH, "match");

        vm.warp(block.timestamp + 24 hours + 1);
        escrow.finalize(REQ_HASH);

        vm.expectRevert(AgentEscrow.AlreadySettled.selector);
        escrow.finalize(REQ_HASH);
    }

    function test_Revert_DoubleSlash() public {
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(REQ_HASH, agent);

        escrow.slash(REQ_HASH);

        vm.expectRevert(AgentEscrow.AlreadySettled.selector);
        escrow.slash(REQ_HASH);
    }

    function test_Revert_DoubleSettleCrossPaths() public {
        bytes32 h1 = keccak256("cross-1");
        bytes32 h2 = keccak256("cross-2");

        vm.startPrank(requester);
        escrow.createBounty{value: REWARD}(h1, agent);
        escrow.createBounty{value: REWARD}(h2, agent);
        vm.stopPrank();

        // Slash h1, then finalize after deadline -> AlreadySettled
        escrow.slash(h1);
        vm.warp(block.timestamp + 24 hours + 1);
        vm.expectRevert(AgentEscrow.AlreadySettled.selector);
        escrow.finalize(h1);

        // Verify & finalize h2, then slash -> AlreadySettled
        vm.warp(block.timestamp - 24 hours);
        escrow.submitVerification(h2, 100, "ipfs://r2", RESP_HASH, "match");
        vm.warp(block.timestamp + 24 hours + 1);
        escrow.finalize(h2);
        vm.expectRevert(AgentEscrow.AlreadySettled.selector);
        escrow.slash(h2);
    }

    function test_Revert_SubmitVerificationAfterWindow() public {
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(REQ_HASH, agent);

        vm.warp(block.timestamp + 24 hours + 1);
        vm.expectRevert(AgentEscrow.ChallengeWindowClosed.selector);
        escrow.submitVerification(REQ_HASH, 100, "ipfs://late", RESP_HASH, "late");
    }

    function test_Revert_ValidationAndEdgeCases() public {
        vm.expectRevert(AgentEscrow.ZeroRegistryAddress.selector);
        new AgentEscrow(address(0));

        vm.prank(requester);
        vm.expectRevert(AgentEscrow.ZeroReward.selector);
        escrow.createBounty{value: 0}(REQ_HASH, agent);

        vm.prank(requester);
        vm.expectRevert(AgentEscrow.InvalidRequestHash.selector);
        escrow.createBounty{value: REWARD}(bytes32(0), agent);

        vm.prank(requester);
        vm.expectRevert(AgentEscrow.ZeroAgentAddress.selector);
        escrow.createBounty{value: REWARD}(REQ_HASH, address(0));

        vm.prank(requester);
        escrow.createBounty{value: REWARD}(REQ_HASH, agent);

        vm.prank(requester);
        vm.expectRevert(AgentEscrow.BountyAlreadyExists.selector);
        escrow.createBounty{value: REWARD}(REQ_HASH, agent);

        bytes32 missing = keccak256("missing");
        vm.expectRevert(AgentEscrow.BountyNotFound.selector);
        escrow.submitVerification(missing, 100, "", RESP_HASH, "");
        vm.expectRevert(AgentEscrow.BountyNotFound.selector);
        escrow.finalize(missing);
        vm.expectRevert(AgentEscrow.BountyNotFound.selector);
        escrow.slash(missing);

        // Finalize without verification after deadline
        vm.warp(block.timestamp + 24 hours + 1);
        vm.expectRevert(AgentEscrow.NotVerified.selector);
        escrow.finalize(REQ_HASH);

        // Slash after window
        vm.expectRevert(AgentEscrow.ChallengeWindowClosed.selector);
        escrow.slash(REQ_HASH);
    }

    function test_Revert_DoubleVerifyAndSettledVerify() public {
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(REQ_HASH, agent);

        escrow.submitVerification(REQ_HASH, 100, "ipfs://1", RESP_HASH, "tag");
        vm.expectRevert(AgentEscrow.AlreadyVerified.selector);
        escrow.submitVerification(REQ_HASH, 100, "ipfs://2", RESP_HASH, "tag");

        escrow.slash(REQ_HASH);
        vm.expectRevert(AgentEscrow.AlreadySettled.selector);
        escrow.submitVerification(REQ_HASH, 100, "ipfs://3", RESP_HASH, "tag");
    }

    function test_Revert_TransferFailedAndReentrancy() public {
        RejectEthReceiver rejector = new RejectEthReceiver();
        bytes32 h1 = keccak256("reject-agent");
        bytes32 h2 = keccak256("reject-req");

        vm.prank(requester);
        escrow.createBounty{value: REWARD}(h1, address(rejector));
        escrow.submitVerification(h1, 100, "ipfs://1", RESP_HASH, "tag");
        vm.warp(block.timestamp + 24 hours + 1);
        vm.expectRevert(AgentEscrow.TransferFailed.selector);
        escrow.finalize(h1);

        vm.deal(address(rejector), 1 ether);
        vm.prank(address(rejector));
        escrow.createBounty{value: REWARD}(h2, agent);
        vm.expectRevert(AgentEscrow.TransferFailed.selector);
        escrow.slash(h2);

        // Reentrancy attempt on finalize
        ReentrantReceiver attacker = new ReentrantReceiver(escrow);
        bytes32 h3 = keccak256("reenter");
        attacker.setTarget(h3, true);
        vm.prank(requester);
        escrow.createBounty{value: REWARD}(h3, address(attacker));
        escrow.submitVerification(h3, 100, "ipfs://1", RESP_HASH, "tag");
        vm.warp(block.timestamp + 24 hours + 1);
        // Reentrant call inside receive() reverts with ReentrancyGuardReentrantCall, causing TransferFailed
        vm.expectRevert(AgentEscrow.TransferFailed.selector);
        escrow.finalize(h3);
    }

    function testFuzz_CreateBountyRandomReward(uint256 reward) public {
        reward = bound(reward, 1 wei, 50 ether);
        bytes32 h = keccak256(abi.encodePacked("fuzz", reward));
        vm.deal(requester, reward);

        vm.prank(requester);
        escrow.createBounty{value: reward}(h, agent);

        AgentEscrow.Bounty memory b = escrow.getBounty(h);
        assertEq(b.reward, reward);
        assertEq(b.requester, requester);
        assertEq(b.agent, agent);
        assertEq(address(escrow).balance, reward);
    }

    function test_GasSnapshot() public {
        bytes32 hFinalize = keccak256("gas-finalize");
        bytes32 hSlash = keccak256("gas-slash");

        vm.prank(requester);
        uint256 g0 = gasleft();
        escrow.createBounty{value: REWARD}(hFinalize, agent);
        uint256 gasCreate = g0 - gasleft();

        uint256 g1 = gasleft();
        escrow.submitVerification(hFinalize, 100, "ipfs://gas", RESP_HASH, "gas");
        uint256 gasSubmit = g1 - gasleft();

        vm.warp(block.timestamp + 24 hours + 1);
        uint256 g2 = gasleft();
        escrow.finalize(hFinalize);
        uint256 gasFinalize = g2 - gasleft();

        vm.prank(requester);
        escrow.createBounty{value: REWARD}(hSlash, agent);
        uint256 g3 = gasleft();
        escrow.slash(hSlash);
        uint256 gasSlash = g3 - gasleft();

        console2.log("gas_createBounty:", gasCreate);
        console2.log("gas_submitVerification:", gasSubmit);
        console2.log("gas_finalize:", gasFinalize);
        console2.log("gas_slash:", gasSlash);

        assertGt(gasCreate, 0);
        assertGt(gasSubmit, 0);
        assertGt(gasFinalize, 0);
        assertGt(gasSlash, 0);
    }

    function test_OptimisticValidationAdapter_DefensiveBehavior() public {
        vm.expectRevert(OptimisticValidationAdapter.ZeroRegistryAddress.selector);
        new OptimisticValidationAdapter(address(0));

        // Verify ABI selectors match Base Sepolia ValidationRegistry
        assertEq(
            bytes4(keccak256("validationRequest(address,uint256,string,bytes32)")),
            bytes4(0xaaf400c4)
        );
        assertEq(
            bytes4(keccak256("validationResponse(bytes32,uint8,string,bytes32,bytes32)")),
            bytes4(0x30e5993a)
        );
        assertEq(
            bytes4(keccak256("getValidationStatus(bytes32)")),
            bytes4(0xff2febfc)
        );
        assertEq(IValidationRegistry.validationRequest.selector, bytes4(0xaaf400c4));
        assertEq(IValidationRegistry.validationResponse.selector, bytes4(0x30e5993a));
        assertEq(IValidationRegistry.getValidationStatus.selector, bytes4(0xff2febfc));

        // Calling validationResponse before validationRequest reverts
        vm.expectRevert(MockValidationRegistry.ValidationRequestRequired.selector);
        registry.validationResponse(REQ_HASH, 100, "ipfs://no-req", RESP_HASH, bytes32("match"));

        // Empty (no record yet) -> false
        assertFalse(adapter.trustSignal(REQ_HASH));

        // Low score (< 50) -> false (validationRequest first, then validationResponse)
        bytes32 lowHash = keccak256("low");
        adapter.submitValidation(lowHash, 0, 25, "ipfs://req-low", "ipfs://low", RESP_HASH, bytes32("mismatch"));
        assertFalse(adapter.trustSignal(lowHash));

        // High score (>= 50) -> true + sync emits event (reuses cached registeredAgentId)
        bytes32 highHash = keccak256("high");
        adapter.submitValidation(highHash, 0, 100, "ipfs://req-high", "ipfs://high", RESP_HASH, bytes32("match"));
        vm.expectEmit(true, false, false, true);
        emit OptimisticValidationAdapter.TrustSignalUpdated(highHash, true);
        bool trusted = adapter.syncTrustSignal(highHash);
        assertTrue(trusted);
        assertTrue(adapter.latestTrustSignal(highHash));

        // Direct validationRequest from validator address & response from wrong sender reverts
        bytes32 unauthHash = keccak256("unauth");
        adapter.requestValidation(address(this), 1, "ipfs://req-unauth", unauthHash);
        vm.prank(challenger);
        vm.expectRevert(MockValidationRegistry.UnauthorizedValidator.selector);
        registry.validationResponse(unauthHash, 100, "ipfs://bad", RESP_HASH, bytes32("bad"));

        // IdentityRegistry-backed registry mints agentId on first validation and reuses on second
        MockIdentityRegistry idReg = new MockIdentityRegistry();
        MockValidationRegistryWithIdentity idBackedReg = new MockValidationRegistryWithIdentity(address(idReg));
        AgentEscrow idEscrow = new AgentEscrow(address(idBackedReg));
        OptimisticValidationAdapter idAdapter = new OptimisticValidationAdapter(address(idBackedReg));
        vm.prank(requester);
        idEscrow.createBounty{value: REWARD}(REQ_HASH, agent);
        idEscrow.submitVerification(REQ_HASH, 100, "ipfs://id-1", RESP_HASH, "");
        bytes32 longTagHash = keccak256("long-tag");
        vm.prank(requester);
        idEscrow.createBounty{value: REWARD}(longTagHash, agent);
        idEscrow.submitVerification(
            longTagHash,
            100,
            "ipfs://id-2",
            RESP_HASH,
            "this-tag-is-longer-than-thirty-two-bytes-so-it-hashes"
        );
        idAdapter.submitValidation(highHash, 0, 100, "ipfs://r", "ipfs://resp", RESP_HASH, bytes32("ok"));
        assertTrue(idAdapter.trustSignal(highHash));
        assertEq(idEscrow.registeredAgentId(), 1);
        assertEq(idAdapter.registeredAgentId(), 2);

        // Reverting registry -> false (does not bubble)
        RevertingValidationRegistry revReg = new RevertingValidationRegistry();
        OptimisticValidationAdapter revAdapter = new OptimisticValidationAdapter(address(revReg));
        assertFalse(revAdapter.trustSignal(REQ_HASH));

        // Empty return registry -> false
        EmptyReturnRegistry emptyReg = new EmptyReturnRegistry();
        OptimisticValidationAdapter emptyAdapter = new OptimisticValidationAdapter(address(emptyReg));
        assertFalse(emptyAdapter.trustSignal(REQ_HASH));

        // Malformed return registry -> false
        MalformedReturnRegistry malReg = new MalformedReturnRegistry();
        OptimisticValidationAdapter malAdapter = new OptimisticValidationAdapter(address(malReg));
        assertFalse(malAdapter.trustSignal(REQ_HASH));

        // EOA (no code) registry -> false
        OptimisticValidationAdapter eoaAdapter = new OptimisticValidationAdapter(makeAddr("eoa"));
        assertFalse(eoaAdapter.trustSignal(REQ_HASH));
    }
}
