// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Test} from "forge-std/Test.sol";
import {AgentEscrowV2} from "../src/AgentEscrowV2.sol";
import {CodeBountyVerifier} from "../src/CodeBountyVerifier.sol";

contract AgentEscrowV2Test is Test {

    AgentEscrowV2 public escrow;
    CodeBountyVerifier public verifierContract;

    address public requester = makeAddr("requester");
    address public agent = makeAddr("agent");
    address public challenger = makeAddr("challenger");

    uint256 public verifier1Pk = 0xA11CE;
    address public verifier1;
    uint256 public verifier2Pk = 0xB0B;
    address public verifier2;
    uint256 public agentPk = 0xCAFE;
    address public agentSigner;

    bytes32 public promptHash = keccak256("fix bug in parser");
    bytes32 public testSuiteHash = keccak256("pytest tests/test_parser.py");
    bytes32 public patchHash = keccak256("diff --git a/parser.py");
    bytes32 public transcriptHash = keccak256("1 passed in 0.02s");

    function setUp() public {
        verifierContract = new CodeBountyVerifier();
        escrow = new AgentEscrowV2(address(verifierContract), 0.01 ether, 0.01 ether, 0.005 ether, 0.01 ether);

        verifier1 = vm.addr(verifier1Pk);
        verifier2 = vm.addr(verifier2Pk);
        agentSigner = vm.addr(agentPk);

        vm.deal(requester, 10 ether);
        vm.deal(agent, 10 ether);
        vm.deal(agentSigner, 10 ether);
        vm.deal(challenger, 10 ether);
        vm.deal(verifier1, 10 ether);
        vm.deal(verifier2, 10 ether);

        vm.prank(verifier1);
        escrow.registerVerifier{value: 0.02 ether}();
        vm.prank(verifier2);
        escrow.registerVerifier{value: 0.02 ether}();
    }

    function _signVerdict(
        uint256 pk,
        bytes32 requestHash,
        bytes32 outputHash,
        uint8 score,
        uint256 nonce
    ) internal pure returns (bytes memory) {
        bytes32 digest = keccak256(abi.encodePacked("\x19Ethereum Signed Message:\n32", keccak256(abi.encode(requestHash, outputHash, score, nonce))));
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(pk, digest);
        return abi.encodePacked(r, s, v);
    }

    function _createClaimDeliver(address _agent, uint256 reward) internal returns (bytes32 requestHash) {
        vm.prank(requester);
        requestHash = escrow.createBounty{value: reward + 0.005 ether}(promptHash, 1, testSuiteHash, _agent, reward);
        vm.prank(_agent);
        escrow.claim{value: 0.01 ether}(requestHash);
        vm.prank(_agent);
        escrow.deliver(requestHash, patchHash);
    }

    function test_happyPath() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        verifierContract.recordResult(req, testSuiteHash, patchHash, transcriptHash, true);

        bytes memory sig = _signVerdict(verifier1Pk, req, patchHash, 100, 1);
        escrow.submitVerdict(req, patchHash, 100, 1, sig);

        vm.warp(block.timestamp + escrow.T_C() + 1);
        uint256 agentBalBefore = agent.balance;
        escrow.finalize(req);
        assertEq(agent.balance, agentBalBefore + 0.11 ether);
    }

    function test_S1_scoreZero_doesNotPay() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        bytes memory sig = _signVerdict(verifier1Pk, req, patchHash, 0, 1);
        escrow.submitVerdict(req, patchHash, 0, 1, sig);

        vm.warp(block.timestamp + escrow.T_C() + 1);
        vm.expectRevert(AgentEscrowV2.ScoreBelowThreshold.selector);
        escrow.finalize(req);
    }

    function test_S2_unregisteredVerifier_reverts() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        uint256 roguePk = 0xDEAD;
        bytes memory sig = _signVerdict(roguePk, req, patchHash, 100, 1);

        vm.expectRevert(AgentEscrowV2.UnregisteredVerifier.selector);
        escrow.submitVerdict(req, patchHash, 100, 1, sig);
    }

    function test_S3_agentSelfVerify_reverts() public {
        vm.prank(agentSigner);
        escrow.registerVerifier{value: 0.01 ether}();

        bytes32 req = _createClaimDeliver(agentSigner, 0.1 ether);
        bytes memory sig = _signVerdict(agentPk, req, patchHash, 100, 1);

        vm.expectRevert(AgentEscrowV2.RoleConflict.selector);
        escrow.submitVerdict(req, patchHash, 100, 1, sig);
    }

    function test_S4_unbondedSlash_reverts() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        vm.prank(challenger);
        vm.expectRevert(AgentEscrowV2.InsufficientBond.selector);
        escrow.openDispute{value: 0}(req);
    }

    function test_S5_conflictingVerdicts_forceDispute() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        bytes memory sig1 = _signVerdict(verifier1Pk, req, patchHash, 100, 1);
        bytes memory sig2 = _signVerdict(verifier2Pk, req, patchHash, 0, 1);

        escrow.submitVerdict(req, patchHash, 100, 1, sig1);
        escrow.submitVerdict(req, patchHash, 0, 1, sig2);

        vm.warp(block.timestamp + escrow.T_C() + 1);
        vm.expectRevert(AgentEscrowV2.DisputeOpen.selector);
        escrow.finalize(req);
    }

    function test_S6_frontRunSameRequestHash_reverts() public {
        vm.prank(requester);
        escrow.createBounty{value: 0.105 ether}(promptHash, 1, testSuiteHash, agent, 0.1 ether);

        vm.prank(requester);
        vm.expectRevert(AgentEscrowV2.BountyAlreadyExists.selector);
        escrow.createBounty{value: 0.105 ether}(promptHash, 1, testSuiteHash, agent, 0.1 ether);
    }

    function test_S7_postDeadline_fraudProofWindow() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        verifierContract.recordResult(req, testSuiteHash, patchHash, transcriptHash, true);

        bytes memory sig = _signVerdict(verifier1Pk, req, patchHash, 100, 1);
        escrow.submitVerdict(req, patchHash, 100, 1, sig);

        vm.warp(block.timestamp + escrow.T_C() + 1);
        escrow.finalize(req);

        // Fraud discovered within 30d window
        verifierContract.recordResult(req, testSuiteHash, patchHash, transcriptHash, false);
        uint256 balBefore = challenger.balance;
        vm.prank(challenger);
        escrow.submitFraudProof(req);
        assertEq(challenger.balance, balBefore + 0.01 ether); // 50% of 0.02 ether verifier bond
    }

    function test_S8_noVerdict_cancelRefunds() public {
        vm.prank(requester);
        bytes32 req = escrow.createBounty{value: 0.105 ether}(promptHash, 2, testSuiteHash, agent, 0.1 ether);
        vm.prank(agent);
        escrow.claim{value: 0.01 ether}(req);

        vm.warp(block.timestamp + escrow.T_V() + escrow.GRACE() + 1);
        uint256 reqBefore = requester.balance;
        uint256 agBefore = agent.balance;
        escrow.cancel(req);

        assertEq(requester.balance, reqBefore + 0.105 ether);
        assertEq(agent.balance, agBefore + 0.01 ether);
    }

    function test_S9_requesterSlashAfterDelivery_forfeitsBond() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        verifierContract.recordResult(req, testSuiteHash, patchHash, transcriptHash, true);

        uint256 agBefore = agent.balance;
        vm.prank(requester);
        escrow.openDispute{value: 0.01 ether}(req);
        assertEq(agent.balance, agBefore + 0.01 ether);
    }

    function testFuzz_rewardAndBond(uint96 rewardRaw, uint96 bondARaw) public {
        uint256 reward = bound(rewardRaw, 0.001 ether, 1 ether);
        uint256 bondA = bound(bondARaw, 0.01 ether, 1 ether);

        vm.deal(requester, reward + 0.01 ether);
        vm.deal(agent, bondA);

        vm.prank(requester);
        bytes32 req = escrow.createBounty{value: reward + 0.005 ether}(promptHash, 99, testSuiteHash, agent, reward);
        vm.prank(agent);
        escrow.claim{value: bondA}(req);
        vm.prank(agent);
        escrow.deliver(req, patchHash);

        bytes memory sig = _signVerdict(verifier1Pk, req, patchHash, 95, 99);
        escrow.submitVerdict(req, patchHash, 95, 99, sig);

        vm.warp(block.timestamp + escrow.T_C() + 1);
        uint256 agBefore = agent.balance;
        escrow.finalize(req);
        assertEq(agent.balance, agBefore + reward + bondA);
    }

    function test_unauthorizedRecordResult_reverts() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        vm.prank(challenger);
        vm.expectRevert(CodeBountyVerifier.UnauthorizedRunner.selector);
        verifierContract.recordResult(req, testSuiteHash, patchHash, transcriptHash, false);
    }

    function test_disputeBeforeRecord_reverts() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        vm.prank(challenger);
        vm.expectRevert(AgentEscrowV2.ResultNotRecorded.selector);
        escrow.openDispute{value: 0.01 ether}(req);
    }

    function test_failedVerdict_refundsWithoutLockup() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        bytes memory sig = _signVerdict(verifier1Pk, req, patchHash, 0, 1);
        escrow.submitVerdict(req, patchHash, 0, 1, sig);

        vm.warp(block.timestamp + escrow.T_C() + 1);
        uint256 reqBefore = requester.balance;
        uint256 agBefore = agent.balance;
        escrow.refundDisputedOrFailed(req);

        assertEq(requester.balance, reqBefore + 0.105 ether);
        assertEq(agent.balance, agBefore + 0.01 ether);
    }

    function test_conflictingVerdict_refundsAfterDeadline() public {
        bytes32 req = _createClaimDeliver(agent, 0.1 ether);
        bytes memory sig1 = _signVerdict(verifier1Pk, req, patchHash, 100, 1);
        bytes memory sig2 = _signVerdict(verifier2Pk, req, patchHash, 0, 1);

        escrow.submitVerdict(req, patchHash, 100, 1, sig1);
        escrow.submitVerdict(req, patchHash, 0, 1, sig2);

        vm.warp(block.timestamp + escrow.T_C() + 1);
        uint256 reqBefore = requester.balance;
        uint256 agBefore = agent.balance;
        escrow.refundDisputedOrFailed(req);

        assertEq(requester.balance, reqBefore + 0.105 ether);
        assertEq(agent.balance, agBefore + 0.01 ether);
    }
}
