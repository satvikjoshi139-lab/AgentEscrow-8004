// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Test, console2} from "forge-std/Test.sol";
import {BondedAgentEscrow} from "../src/BondedAgentEscrow.sol";

contract RejectReceiver {
    receive() external payable {
        revert("REJECT_ETH");
    }
}

contract ReentrantWithdrawActor {
    BondedAgentEscrow public escrow;
    bool public reentered;

    constructor(BondedAgentEscrow _escrow) {
        escrow = _escrow;
    }

    function doChallenge(bytes32 id) external payable {
        escrow.challenge{value: msg.value}(id, keccak256("reenter-ev"));
    }

    function triggerWithdraw() external {
        escrow.withdraw();
    }

    receive() external payable {
        if (!reentered) {
            reentered = true;
            escrow.withdraw();
        }
    }
}

contract BondedAgentTest is Test {
    BondedAgentEscrow internal escrow;
    BondedAgentEscrow internal escrow60;

    address internal treasury = makeAddr("treasury");
    address internal requester = makeAddr("requester");
    address internal agent = makeAddr("agent");
    address internal challenger = makeAddr("challenger");
    address internal attacker = makeAddr("attacker");
    address internal v1 = makeAddr("v1");
    address internal v2 = makeAddr("v2");
    address internal v3 = makeAddr("v3");

    uint256 internal constant REWARD = 1 ether;
    uint256 internal constant BOND = 1 ether;
    uint256 internal constant CHAL_BOND = 0.25 ether;
    uint16 internal constant ALPHA_BPS = 5000; // 50%

    bytes32 internal constant PROMPT_H = keccak256("prompt");
    bytes32 internal constant SCHEMA_H = keccak256("schema");
    bytes32 internal constant OUT_H = keccak256("output");
    bytes32 internal constant EV_H = keccak256("evidence");

    function setUp() public {
        escrow = new BondedAgentEscrow(treasury, ALPHA_BPS, 86400, 86400, 86400);
        escrow60 = new BondedAgentEscrow(treasury, ALPHA_BPS, 60, 60, 60);
        address[6] memory actors = [requester, agent, challenger, attacker, v1, v2];
        for (uint256 i = 0; i < actors.length; ++i) {
            vm.deal(actors[i], 100 ether);
        }
        vm.deal(v3, 100 ether);
    }

    function _vals3() internal view returns (address[] memory vs) {
        vs = new address[](3);
        vs[0] = v1;
        vs[1] = v2;
        vs[2] = v3;
    }

    function _createDefault(BondedAgentEscrow target, bytes32 salt, uint8 q, uint8 t) internal returns (bytes32 id) {
        vm.prank(requester);
        id = target.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, salt, agent, _vals3(), q, t, BOND, CHAL_BOND);
    }

    // --- Bonded S1-S11 Closure of Prototype Vulnerabilities ---

    function test_Bonded_S1_ScoreZeroChallengeSucceedsSlashesAgent() public {
        bytes32 id = _createDefault(escrow, keccak256("S1"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://out");

        vm.prank(challenger);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);

        vm.prank(v1);
        escrow.attest(id, 0);
        vm.prank(v2);
        escrow.attest(id, 0);

        uint256 rDead = escrow.getBounty(id).resolutionDeadline;
        vm.warp(rDead + 1);
        escrow.finalize(id);

        assertEq(escrow.credits(requester), REWARD);
        assertEq(escrow.credits(challenger), CHAL_BOND + 0.5 ether);
        assertEq(escrow.credits(treasury), 0.5 ether);
        assertEq(escrow.credits(agent), 0);
        console2.log("BONDED_RESULT|S1|bad_work_slashed|PASS");
    }

    function test_Bonded_S2_ArbitraryEoaAttestRevertsNotValidator() public {
        bytes32 id = _createDefault(escrow, keccak256("S2"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://out");
        vm.prank(challenger);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);

        vm.prank(attacker);
        vm.expectRevert(BondedAgentEscrow.NotValidator.selector);
        escrow.attest(id, 100);
        console2.log("BONDED_RESULT|S2|non_validator_reverts|PASS");
    }

    function test_Bonded_S3_AgentSelfAttestAndChallengeRevert() public {
        address[] memory badVals = new address[](2);
        badVals[0] = v1;
        badVals[1] = agent;
        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.AgentCannotBeValidator.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("S3a"), agent, badVals, 1, 80, BOND, CHAL_BOND);

        bytes32 id = _createDefault(escrow, keccak256("S3b"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://out");

        vm.prank(agent);
        vm.expectRevert(BondedAgentEscrow.AgentCannotChallenge.selector);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);

        vm.prank(challenger);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);

        vm.prank(agent);
        vm.expectRevert(BondedAgentEscrow.NotValidator.selector);
        escrow.attest(id, 100);
        console2.log("BONDED_RESULT|S3|agent_self_attest_and_challenge_blocked|PASS");
    }

    function test_Bonded_S4_UnrelatedChallengeOnHonestWorkForfeitsBc() public {
        bytes32 id = _createDefault(escrow, keccak256("S4"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://out");

        vm.prank(attacker);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);

        vm.prank(v1);
        escrow.attest(id, 95);
        vm.prank(v2);
        escrow.attest(id, 90);

        vm.warp(escrow.getBounty(id).resolutionDeadline + 1);
        escrow.finalize(id);

        assertEq(escrow.credits(agent), REWARD + BOND + CHAL_BOND);
        assertEq(escrow.credits(attacker), 0);
        assertEq(escrow.credits(requester), 0);
        console2.log("BONDED_RESULT|S4|false_challenger_loses_Bc|PASS");
    }

    function test_Bonded_S5_NoSingleWriterLockValidatorsAttestIndependently() public {
        bytes32 id = _createDefault(escrow, keccak256("S5"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://out");
        vm.prank(challenger);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);

        // Unauthorized attacker fails; honest validators all attest without lock
        vm.prank(attacker);
        vm.expectRevert(BondedAgentEscrow.NotValidator.selector);
        escrow.attest(id, 0);

        vm.prank(v1);
        escrow.attest(id, 100);
        vm.prank(v2);
        escrow.attest(id, 90);
        vm.prank(v3);
        escrow.attest(id, 85);

        assertEq(escrow.getAttestations(id).length, 3);
        console2.log("BONDED_RESULT|S5|multi_validator_no_single_writer_lock|PASS");
    }

    function test_Bonded_S6_FrontRunCreateBountyHasSeparateRequesterId() public {
        vm.prank(attacker);
        bytes32 atkId = escrow.createBounty{value: 1 wei}(PROMPT_H, SCHEMA_H, keccak256("S6"), attacker, _vals3(), 2, 80, BOND, CHAL_BOND);

        vm.prank(requester);
        bytes32 reqId = escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("S6"), agent, _vals3(), 2, 80, BOND, CHAL_BOND);

        assertTrue(atkId != reqId);
        assertEq(escrow.getBounty(reqId).requester, requester);
        console2.log("BONDED_RESULT|S6|frontrun_isolated_by_sender_id|PASS");
    }

    function test_Bonded_S7_ChallengeAtLastAllowedSecondSucceeds() public {
        bytes32 id = _createDefault(escrow, keccak256("S7"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://out");

        uint256 chEnd = escrow.getBounty(id).challengeEnd;
        vm.warp(chEnd); // exact boundary <= challengeEnd
        vm.prank(challenger);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);

        assertTrue(escrow.getBounty(id).challenged);
        assertEq(escrow.getBounty(id).resolutionDeadline, chEnd + escrow.attestWindow());
        console2.log("BONDED_RESULT|S7|last_second_challenge_opens_attest_window|PASS");
    }

    function test_Bonded_S8_UnsubmittedReclaimUnverifiedNoStrandedFunds() public {
        bytes32 id = _createDefault(escrow, keccak256("S8"), 2, 80);
        uint256 subDead = escrow.getBounty(id).submitDeadline;
        vm.warp(subDead + 1);

        vm.prank(requester);
        escrow.reclaimUnverified(id);

        assertEq(escrow.credits(requester), REWARD);
        vm.prank(requester);
        escrow.withdraw();
        assertEq(address(escrow).balance, 0);
        console2.log("BONDED_RESULT|S8|reclaim_unverified_prevents_stranded_funds|PASS");
    }

    function test_Bonded_S9_RequesterChallengeOnValidWorkLosesBc() public {
        bytes32 id = _createDefault(escrow, keccak256("S9"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://out");

        vm.prank(requester);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);

        vm.prank(v1);
        escrow.attest(id, 90);
        vm.prank(v2);
        escrow.attest(id, 85);

        vm.warp(escrow.getBounty(id).resolutionDeadline + 1);
        escrow.finalize(id);

        assertEq(escrow.credits(agent), REWARD + BOND + CHAL_BOND);
        assertEq(escrow.credits(requester), 0);
        console2.log("BONDED_RESULT|S9|requester_false_challenge_loses_Bc|PASS");
    }

    function test_Bonded_S10_GrieferDisputesValidWorkLosesMinChallengeBond() public {
        bytes32 id = _createDefault(escrow, keccak256("S10"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://out");

        vm.prank(challenger);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);

        vm.prank(v1);
        escrow.attest(id, 80);
        vm.prank(v2);
        escrow.attest(id, 95);

        vm.warp(escrow.getBounty(id).resolutionDeadline + 1);
        escrow.finalize(id);

        assertEq(escrow.credits(challenger), 0);
        assertEq(escrow.credits(agent), REWARD + BOND + CHAL_BOND);
        console2.log("BONDED_RESULT|S10|griefer_forfeits_Bc|PASS");
    }

    function test_Bonded_S11_ColludingAttestorBlockedBothDirections() public {
        // Direction A: one rogue score=100 cannot override two score=0 when Q=3
        bytes32 idA = _createDefault(escrow, keccak256("S11a"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(idA, OUT_H, "ipfs://bad");
        vm.prank(challenger);
        escrow.challenge{value: CHAL_BOND}(idA, EV_H);

        vm.prank(v1);
        escrow.attest(idA, 100); // rogue high
        vm.prank(v2);
        escrow.attest(idA, 0);
        vm.prank(v3);
        escrow.attest(idA, 0);

        vm.warp(escrow.getBounty(idA).resolutionDeadline + 1);
        escrow.finalize(idA);
        assertEq(escrow.credits(requester), REWARD);
        assertEq(escrow.credits(treasury), 0.5 ether);

        // Direction B: one rogue score=0 cannot sink two high scores (>= T)
        bytes32 idB = _createDefault(escrow, keccak256("S11b"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(idB, OUT_H, "ipfs://good");
        vm.prank(challenger);
        escrow.challenge{value: CHAL_BOND}(idB, EV_H);

        vm.prank(v1);
        escrow.attest(idB, 0); // rogue low
        vm.prank(v2);
        escrow.attest(idB, 92);
        vm.prank(v3);
        escrow.attest(idB, 84); // also exercises insertion sort shift (92 -> 84)

        vm.warp(escrow.getBounty(idB).resolutionDeadline + 1);
        escrow.finalize(idB);
        assertEq(escrow.credits(agent), REWARD + BOND + CHAL_BOND);
        console2.log("BONDED_RESULT|S11|median_blocks_single_rogue_both_directions|PASS");
    }

    // --- Window Variants (60s), No-Fault, Pull Settlement & Edge Cases ---

    function test_60sVariants_HappyChallengeSuccessNoFault() public {
        // Happy path (60s)
        bytes32 idH = _createDefault(escrow60, keccak256("60h"), 2, 80);
        vm.prank(agent);
        escrow60.submitWork{value: BOND}(idH, OUT_H, "ipfs://h");
        vm.warp(escrow60.getBounty(idH).challengeEnd + 1);
        escrow60.finalize(idH);
        assertEq(escrow60.credits(agent), REWARD + BOND);

        // Challenge success (60s)
        bytes32 idS = _createDefault(escrow60, keccak256("60s"), 2, 80);
        vm.prank(agent);
        escrow60.submitWork{value: BOND}(idS, OUT_H, "ipfs://s");
        vm.prank(challenger);
        escrow60.challenge{value: CHAL_BOND}(idS, EV_H);
        vm.prank(v1);
        escrow60.attest(idS, 10);
        vm.prank(v2);
        escrow60.attest(idS, 20);
        vm.warp(escrow60.getBounty(idS).resolutionDeadline + 1);
        escrow60.finalize(idS);
        assertEq(escrow60.credits(requester), REWARD);

        // No-fault path (< Q attestations, 60s)
        bytes32 idN = _createDefault(escrow60, keccak256("60n"), 2, 80);
        vm.prank(agent);
        escrow60.submitWork{value: BOND}(idN, OUT_H, "ipfs://n");
        vm.prank(challenger);
        escrow60.challenge{value: CHAL_BOND}(idN, EV_H);
        vm.prank(v1);
        escrow60.attest(idN, 100); // only 1 < Q=2
        vm.warp(escrow60.getBounty(idN).resolutionDeadline + 1);
        escrow60.finalize(idN);

        assertEq(escrow60.credits(requester), REWARD * 2);
        assertEq(escrow60.credits(agent), REWARD + BOND + BOND);
        assertEq(escrow60.credits(challenger), CHAL_BOND + 0.5 ether + CHAL_BOND);
    }

    function test_RevertingReceiverCannotBlockSettlement() public {
        RejectReceiver badAgent = new RejectReceiver();
        vm.deal(address(badAgent), 5 ether);

        vm.prank(requester);
        bytes32 id = escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("rev"), address(badAgent), _vals3(), 2, 80, BOND, CHAL_BOND);
        vm.prank(address(badAgent));
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://badagent");

        // No-fault so both agent and requester and challenger get credits
        vm.prank(challenger);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);
        vm.warp(escrow.getBounty(id).resolutionDeadline + 1);
        escrow.finalize(id);

        // badAgent withdraw reverts, but requester and challenger still withdraw cleanly!
        vm.prank(address(badAgent));
        vm.expectRevert(BondedAgentEscrow.TransferFailed.selector);
        escrow.withdraw();

        vm.prank(requester);
        escrow.withdraw();
        vm.prank(challenger);
        escrow.withdraw();

        assertEq(escrow.credits(requester), 0);
        assertEq(escrow.credits(challenger), 0);
        assertEq(address(escrow).balance, BOND); // only badAgent's unclaimed B remains
    }

    function test_ValidationReverts_ConstructorAndCreate() public {
        // Constructor errors
        vm.expectRevert(BondedAgentEscrow.ZeroTreasury.selector);
        new BondedAgentEscrow(address(0), ALPHA_BPS, 60, 60, 60);
        vm.expectRevert(BondedAgentEscrow.InvalidAlpha.selector);
        new BondedAgentEscrow(treasury, 0, 60, 60, 60);
        vm.expectRevert(BondedAgentEscrow.InvalidAlpha.selector);
        new BondedAgentEscrow(treasury, 10001, 60, 60, 60);
        vm.expectRevert(BondedAgentEscrow.InvalidWindow.selector);
        new BondedAgentEscrow(treasury, ALPHA_BPS, 0, 60, 60);
        vm.expectRevert(BondedAgentEscrow.InvalidWindow.selector);
        new BondedAgentEscrow(treasury, ALPHA_BPS, 60, 0, 60);
        vm.expectRevert(BondedAgentEscrow.InvalidWindow.selector);
        new BondedAgentEscrow(treasury, ALPHA_BPS, 60, 60, 0);

        // createBounty validation reverts
        address[] memory vs = _vals3();
        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.ZeroReward.selector);
        escrow.createBounty{value: 0}(PROMPT_H, SCHEMA_H, keccak256("e1"), agent, vs, 2, 80, BOND, CHAL_BOND);

        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.ZeroAgent.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("e2"), address(0), vs, 2, 80, BOND, CHAL_BOND);

        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.InvalidValidatorCount.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("e3"), agent, new address[](0), 1, 80, BOND, CHAL_BOND);

        address[] memory tooMany = new address[](16);
        for (uint256 i = 0; i < 16; ++i) {
            tooMany[i] = address(uint160(0x1000 + i));
        }
        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.InvalidValidatorCount.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("e4"), agent, tooMany, 1, 80, BOND, CHAL_BOND);

        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.InvalidQuorum.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("e5"), agent, vs, 0, 80, BOND, CHAL_BOND);

        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.InvalidQuorum.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("e6"), agent, vs, 4, 80, BOND, CHAL_BOND);

        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.InvalidThreshold.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("e7"), agent, vs, 2, 0, BOND, CHAL_BOND);

        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.InvalidThreshold.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("e8"), agent, vs, 2, 101, BOND, CHAL_BOND);

        address[] memory zeroVal = new address[](2);
        zeroVal[0] = v1;
        zeroVal[1] = address(0);
        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.ZeroValidator.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("e9"), agent, zeroVal, 1, 80, BOND, CHAL_BOND);

        address[] memory dupVal = new address[](2);
        dupVal[0] = v1;
        dupVal[1] = v1;
        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.DuplicateValidator.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("e10"), agent, dupVal, 1, 80, BOND, CHAL_BOND);

        bytes32 id = _createDefault(escrow, keccak256("cov"), 2, 80);
        assertEq(escrow.computeBountyId(requester, PROMPT_H, SCHEMA_H, keccak256("cov")), id);
        assertEq(escrow.getValidators(id).length, 3);

        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.BountyAlreadyExists.selector);
        escrow.createBounty{value: REWARD}(PROMPT_H, SCHEMA_H, keccak256("cov"), agent, vs, 2, 80, BOND, CHAL_BOND);
    }

    function test_ValidationReverts_SubmitAndChallenge() public {
        bytes32 missing = keccak256("missing");
        vm.expectRevert(BondedAgentEscrow.BountyNotFound.selector);
        escrow.submitWork(missing, OUT_H, "");
        vm.expectRevert(BondedAgentEscrow.BountyNotFound.selector);
        escrow.challenge(missing, EV_H);
        vm.expectRevert(BondedAgentEscrow.BountyNotFound.selector);
        escrow.attest(missing, 50);
        vm.expectRevert(BondedAgentEscrow.BountyNotFound.selector);
        escrow.finalize(missing);
        vm.expectRevert(BondedAgentEscrow.BountyNotFound.selector);
        escrow.reclaimUnverified(missing);

        bytes32 id = _createDefault(escrow, keccak256("subch"), 2, 80);
        vm.prank(attacker);
        vm.expectRevert(BondedAgentEscrow.NotRequester.selector);
        escrow.reclaimUnverified(id);
        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.SubmitWindowActive.selector);
        escrow.reclaimUnverified(id);
        vm.prank(challenger);
        vm.expectRevert(BondedAgentEscrow.WorkNotSubmitted.selector);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);
        vm.expectRevert(BondedAgentEscrow.WorkNotSubmitted.selector);
        escrow.finalize(id);

        vm.prank(attacker);
        vm.expectRevert(BondedAgentEscrow.NotAgent.selector);
        escrow.submitWork{value: BOND}(id, OUT_H, "");
        vm.prank(agent);
        vm.expectRevert(BondedAgentEscrow.InsufficientBond.selector);
        escrow.submitWork{value: BOND - 1}(id, OUT_H, "");

        vm.prank(agent);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://ok");
        vm.prank(agent);
        vm.expectRevert(BondedAgentEscrow.AlreadySubmitted.selector);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://dup");
        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.AlreadySubmitted.selector);
        escrow.reclaimUnverified(id);

        bytes32 idLate = _createDefault(escrow, keccak256("lateSub"), 2, 80);
        vm.warp(escrow.getBounty(idLate).submitDeadline + 1);
        vm.prank(agent);
        vm.expectRevert(BondedAgentEscrow.SubmitWindowClosed.selector);
        escrow.submitWork{value: BOND}(idLate, OUT_H, "");
        vm.prank(requester);
        escrow.reclaimUnverified(idLate);
        vm.prank(requester);
        vm.expectRevert(BondedAgentEscrow.AlreadySettled.selector);
        escrow.reclaimUnverified(idLate);

        bytes32 idChLate = _createDefault(escrow, keccak256("lateCh"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(idChLate, OUT_H, "ipfs://ok");
        vm.warp(escrow.getBounty(idChLate).challengeEnd + 1);
        vm.prank(challenger);
        vm.expectRevert(BondedAgentEscrow.ChallengeWindowClosed.selector);
        escrow.challenge{value: CHAL_BOND}(idChLate, EV_H);
    }

    function test_ValidationReverts_AttestFinalizeWithdrawAndReentrancy() public {
        bytes32 id = _createDefault(escrow, keccak256("attfin"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(id, OUT_H, "ipfs://ok");

        vm.prank(v1);
        vm.expectRevert(BondedAgentEscrow.NotChallenged.selector);
        escrow.attest(id, 90);
        vm.expectRevert(BondedAgentEscrow.ChallengeWindowActive.selector);
        escrow.finalize(id);
        vm.prank(challenger);
        vm.expectRevert(BondedAgentEscrow.InsufficientChallengeBond.selector);
        escrow.challenge{value: CHAL_BOND - 1}(id, EV_H);

        vm.prank(v3);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);
        vm.prank(challenger);
        vm.expectRevert(BondedAgentEscrow.AlreadyChallenged.selector);
        escrow.challenge{value: CHAL_BOND}(id, EV_H);
        vm.prank(v3);
        vm.expectRevert(BondedAgentEscrow.ChallengerCannotAttest.selector);
        escrow.attest(id, 0);
        vm.prank(v1);
        vm.expectRevert(BondedAgentEscrow.InvalidScore.selector);
        escrow.attest(id, 101);

        vm.prank(v1);
        escrow.attest(id, 90);
        vm.prank(v1);
        vm.expectRevert(BondedAgentEscrow.AlreadyAttested.selector);
        escrow.attest(id, 90);
        vm.prank(v2);
        escrow.attest(id, 85);

        vm.expectRevert(BondedAgentEscrow.AttestWindowActive.selector);
        escrow.finalize(id);
        vm.warp(escrow.getBounty(id).resolutionDeadline + 1);
        vm.prank(v2);
        vm.expectRevert(BondedAgentEscrow.AttestWindowClosed.selector);
        escrow.attest(id, 95);

        escrow.finalize(id);
        vm.expectRevert(BondedAgentEscrow.AlreadySettled.selector);
        escrow.finalize(id);

        vm.prank(attacker);
        vm.expectRevert(BondedAgentEscrow.NothingToWithdraw.selector);
        escrow.withdraw();
        vm.prank(agent);
        escrow.withdraw();
        assertEq(escrow.credits(agent), 0);

        bytes32 idRe = _createDefault(escrow, keccak256("reen"), 2, 80);
        vm.prank(agent);
        escrow.submitWork{value: BOND}(idRe, OUT_H, "ipfs://bad");
        ReentrantWithdrawActor reActor = new ReentrantWithdrawActor(escrow);
        vm.deal(address(reActor), 2 ether);
        reActor.doChallenge{value: CHAL_BOND}(idRe);
        vm.prank(v1);
        escrow.attest(idRe, 0);
        vm.prank(v2);
        escrow.attest(idRe, 10);
        vm.warp(escrow.getBounty(idRe).resolutionDeadline + 1);
        escrow.finalize(idRe);
        vm.expectRevert(BondedAgentEscrow.TransferFailed.selector);
        reActor.triggerWithdraw();
    }
}
