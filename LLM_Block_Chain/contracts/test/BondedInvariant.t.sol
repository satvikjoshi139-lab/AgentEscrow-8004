// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Test} from "forge-std/Test.sol";
import {StdInvariant} from "forge-std/StdInvariant.sol";
import {BondedAgentEscrow} from "../src/BondedAgentEscrow.sol";

contract BondedEscrowHandler is Test {
    BondedAgentEscrow public escrow;

    address public treasury;
    address[] public actors;
    address[3] public validators;

    bytes32[] public createdIds;
    mapping(bytes32 => uint256) public settleCount;

    uint256 public totalDeposited;
    uint256 public totalWithdrawn;
    uint256 public ghostUnsettledEscrows;
    uint256 public ghostTotalCredits;
    bool public ghostDoubleSettled;
    uint256 public saltNonce;

    constructor(BondedAgentEscrow _escrow, address _treasury) {
        escrow = _escrow;
        treasury = _treasury;
        for (uint256 i = 0; i < 6; ++i) {
            address a = address(uint160(0x2000 + i));
            actors.push(a);
            vm.deal(a, 1000 ether);
        }
        actors.push(_treasury);
        validators[0] = address(uint160(0x3001));
        validators[1] = address(uint160(0x3002));
        validators[2] = address(uint160(0x3003));
        for (uint256 i = 0; i < 3; ++i) {
            actors.push(validators[i]);
        }
    }

    function act_createBounty(uint256 actorIdx, uint256 agentIdx, uint256 rewardSeed, uint8 quorumSeed, uint8 threshSeed) external {
        address req = actors[actorIdx % 6];
        address ag = actors[agentIdx % 6];
        uint256 rew = bound(rewardSeed, 1 wei, 2 ether);
        uint8 q = uint8(bound(quorumSeed, 1, 3));
        uint8 t = uint8(bound(threshSeed, 1, 100));

        address[] memory vs = new address[](3);
        vs[0] = validators[0];
        vs[1] = validators[1];
        vs[2] = validators[2];

        ++saltNonce;
        vm.prank(req);
        bytes32 id = escrow.createBounty{value: rew}(
            keccak256("p"),
            keccak256("s"),
            bytes32(saltNonce),
            ag,
            vs,
            q,
            t,
            0.2 ether,
            0.05 ether
        );
        createdIds.push(id);
        totalDeposited += rew;
        ghostUnsettledEscrows += rew;
    }

    function act_submitWork(uint256 idIdx, uint256 bondSeed) external {
        if (createdIds.length == 0) return;
        bytes32 id = createdIds[idIdx % createdIds.length];
        BondedAgentEscrow.Bounty memory b = escrow.getBounty(id);
        if (b.submitted || block.timestamp > b.submitDeadline) return;

        uint256 bVal = bound(bondSeed, b.minBond, 1 ether);
        vm.prank(b.agent);
        escrow.submitWork{value: bVal}(id, keccak256("out"), "ipfs://x");
        totalDeposited += bVal;
        ghostUnsettledEscrows += bVal;
    }

    function act_challenge(uint256 idIdx, uint256 actorIdx, uint256 bcSeed) external {
        if (createdIds.length == 0) return;
        bytes32 id = createdIds[idIdx % createdIds.length];
        BondedAgentEscrow.Bounty memory b = escrow.getBounty(id);
        address chal = actors[actorIdx % 6];
        if (!b.submitted || b.challenged || chal == b.agent || block.timestamp > b.challengeEnd) return;

        uint256 bcVal = bound(bcSeed, b.minChallengeBond, 0.5 ether);
        vm.prank(chal);
        escrow.challenge{value: bcVal}(id, keccak256("ev"));
        totalDeposited += bcVal;
        ghostUnsettledEscrows += bcVal;
    }

    function act_attest(uint256 idIdx, uint256 valIdx, uint8 scoreSeed) external {
        if (createdIds.length == 0) return;
        bytes32 id = createdIds[idIdx % createdIds.length];
        BondedAgentEscrow.Bounty memory b = escrow.getBounty(id);
        address v = validators[valIdx % 3];
        if (!b.challenged || block.timestamp > b.resolutionDeadline) return;
        if (v == b.challenger || escrow.hasAttested(id, v)) return;

        uint8 sc = uint8(bound(scoreSeed, 0, 100));
        vm.prank(v);
        escrow.attest(id, sc);
    }

    function act_warp(uint256 dtSeed) external {
        uint256 dt = bound(dtSeed, 1, 90000);
        vm.warp(block.timestamp + dt);
    }

    function act_finalizeOrReclaim(uint256 idIdx) external {
        if (createdIds.length == 0) return;
        bytes32 id = createdIds[idIdx % createdIds.length];
        BondedAgentEscrow.Bounty memory b = escrow.getBounty(id);
        if (b.settled) return;

        if (!b.submitted) {
            if (block.timestamp > b.submitDeadline) {
                vm.prank(b.requester);
                escrow.reclaimUnverified(id);
                ++settleCount[id];
                if (settleCount[id] > 1) ghostDoubleSettled = true;
                ghostUnsettledEscrows -= b.reward;
                ghostTotalCredits += b.reward;
            }
            return;
        }
        if ((!b.challenged && block.timestamp > b.challengeEnd) || (b.challenged && block.timestamp > b.resolutionDeadline)) {
            escrow.finalize(id);
            ++settleCount[id];
            if (settleCount[id] > 1) ghostDoubleSettled = true;
            uint256 sumEsc = b.reward + b.bond + b.challengeBond;
            ghostUnsettledEscrows -= sumEsc;
            ghostTotalCredits += sumEsc;
        }
    }

    function act_withdraw(uint256 actorIdx) external {
        address a = actors[actorIdx % actors.length];
        uint256 cr = escrow.credits(a);
        if (cr == 0) return;
        vm.prank(a);
        escrow.withdraw();
        totalWithdrawn += cr;
        ghostTotalCredits -= cr;
    }

    function createdCount() external view returns (uint256) {
        return createdIds.length;
    }

    function actorCount() external view returns (uint256) {
        return actors.length;
    }
}

contract BondedInvariantTest is StdInvariant, Test {
    BondedAgentEscrow internal escrow;
    BondedEscrowHandler internal handler;
    address internal treasury = makeAddr("treasury");

    function setUp() public {
        escrow = new BondedAgentEscrow(treasury, 5000, 60, 60, 60);
        handler = new BondedEscrowHandler(escrow, treasury);
        targetContract(address(handler));
    }

    /// @notice I1: Contract ETH balance equals unsettled escrows plus unwithdrawn pull credits (O(1) ghost check).
    function invariant_I1_BalanceConservation() public view {
        assertEq(address(escrow).balance, handler.ghostUnsettledEscrows() + handler.ghostTotalCredits());
    }

    /// @notice I2: Every created bounty settles at most once.
    function invariant_I2_SingleSettlement() public view {
        assertFalse(handler.ghostDoubleSettled());
    }

    /// @notice I3: Total withdrawn never exceeds total deposited.
    function invariant_I3_WithdrawnNeverExceedsDeposited() public view {
        assertLe(handler.totalWithdrawn(), handler.totalDeposited());
    }

    /// @notice I4: After all windows pass, every bounty settles and draining credits leaves zero ETH locked.
    function afterInvariant() public {
        _verifyI4BoundedLivenessZeroDust();
    }

    function _verifyI4BoundedLivenessZeroDust() internal {
        vm.warp(block.timestamp + 365 days);

        uint256 n = handler.createdCount();
        for (uint256 i = 0; i < n; ++i) {
            bytes32 id = handler.createdIds(i);
            BondedAgentEscrow.Bounty memory b = escrow.getBounty(id);
            if (!b.settled) {
                if (!b.submitted) {
                    vm.prank(b.requester);
                    escrow.reclaimUnverified(id);
                } else {
                    escrow.finalize(id);
                }
                assertTrue(escrow.getBounty(id).settled);
            }
        }

        uint256 na = handler.actorCount();
        for (uint256 j = 0; j < na; ++j) {
            address a = handler.actors(j);
            if (escrow.credits(a) > 0) {
                vm.prank(a);
                escrow.withdraw();
            }
        }
        assertEq(address(escrow).balance, 0);
    }

    function test_I4_BoundedLivenessZeroDust_DeterministicMix() public {
        handler.act_createBounty(0, 1, 1 ether, 2, 80);
        handler.act_createBounty(1, 2, 0.5 ether, 2, 80);
        handler.act_submitWork(1, 0.4 ether);
        handler.act_challenge(1, 3, 0.1 ether);
        handler.act_attest(1, 0, 90);
        _verifyI4BoundedLivenessZeroDust();
    }
}
