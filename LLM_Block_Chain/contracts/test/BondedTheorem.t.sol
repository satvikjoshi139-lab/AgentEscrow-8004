// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Test, console2} from "forge-std/Test.sol";
import {BondedAgentEscrow} from "../src/BondedAgentEscrow.sol";

/// @notice Seeded 600-trial (reduced from the preregistered 2,000, see PREREGISTRATION_bonded_amend.md) on-chain Monte-Carlo checks of Theorem 5 and Theorem 1/4 bounds.
/// @dev Dataset label: MEASURED-LOCAL-EVM | Status: NEEDS HUMAN REVIEW.
///      Explicit assumption: gas price g_tx = 0 (and Theorem 5 gas constant g = 0 in simulated payoffs).
///      Each cell runs in its own test function so gas stays well within Foundry's 1.07B per-call cap.
contract BondedTheoremTest is Test {
    uint256 internal constant N_TRIALS = 600;
    uint256 internal constant REWARD = 1 ether;
    uint8 internal constant QUORUM = 1;
    uint8 internal constant THRESHOLD = 80;

    address internal treasury = makeAddr("thm_treasury");
    address internal requester = makeAddr("thm_requester");
    address internal agent = makeAddr("thm_agent");
    address internal griefer = makeAddr("thm_griefer");
    address internal challenger = makeAddr("thm_challenger");
    address internal v1 = makeAddr("thm_v1");

    function setUp() public {
        vm.txGasPrice(0);
        vm.deal(requester, 1_000_000 ether);
        vm.deal(agent, 1_000_000 ether);
        vm.deal(griefer, 1_000_000 ether);
        vm.deal(challenger, 1_000_000 ether);
    }

    function _vals1() internal view returns (address[] memory vs) {
        vs = new address[](1);
        vs[0] = v1;
    }

    function _randBps(bytes32 tag, uint256 trial) internal pure returns (uint256) {
        return uint256(keccak256(abi.encodePacked(tag, trial))) % 10_000;
    }

    function _runTheorem5Cell(
        string memory label,
        uint256 rBps,
        uint16 alphaBps,
        uint256 bondWei,
        uint256 bcWei,
        bool expectPositive
    ) internal {
        BondedAgentEscrow escrow = new BondedAgentEscrow(treasury, alphaBps, 60, 60, 60);
        address[] memory vs = _vals1();
        int256 totalNet = 0;
        bytes32 tag = keccak256(abi.encodePacked("THM5", label, bcWei));

        for (uint256 i = 0; i < N_TRIALS; ++i) {
            vm.prank(requester);
            bytes32 id = escrow.createBounty{value: REWARD}(
                keccak256("p"),
                keccak256("s"),
                bytes32(i + 1),
                agent,
                vs,
                QUORUM,
                THRESHOLD,
                bondWei,
                bcWei
            );
            vm.prank(agent);
            escrow.submitWork{value: bondWei}(id, keccak256("honest"), "ipfs://ok");

            uint256 crBefore = escrow.credits(griefer);
            vm.prank(griefer);
            escrow.challenge{value: bcWei}(id, keccak256("grief"));

            bool falseReject = _randBps(tag, i) < rBps;
            vm.prank(v1);
            escrow.attest(id, falseReject ? 0 : 100);

            vm.warp(escrow.getBounty(id).resolutionDeadline + 1);
            escrow.finalize(id);
            uint256 crAfter = escrow.credits(griefer);

            int256 net = int256(crAfter - crBefore) - int256(bcWei);
            totalNet += net;
        }

        int256 meanPayoffWei = totalNet / int256(N_TRIALS);
        int256 theoryWei = (int256(rBps) * int256(uint256(alphaBps)) * int256(bondWei)) / 100_000_000
            - (int256(10_000 - rBps) * int256(bcWei)) / 10_000;

        int256 diff = meanPayoffWei > theoryWei ? (meanPayoffWei - theoryWei) : (theoryWei - meanPayoffWei);
        assertLe(diff, 0.05 ether);
        if (expectPositive) {
            assertGt(meanPayoffWei, 0);
        } else {
            assertLt(meanPayoffWei, 0);
        }
        console2.log(string.concat("THM5|", label, "|mean:", vm.toString(meanPayoffWei), "|theory:", vm.toString(theoryWei)));
    }

    function test_Theorem5_Cell1_r10_a100_B100_below() public {
        _runTheorem5Cell("c1_below_0.5x", 1000, 10000, 1 ether, 0.055555 ether, true);
    }

    function test_Theorem5_Cell1_r10_a100_B100_above() public {
        _runTheorem5Cell("c1_above_1.5x", 1000, 10000, 1 ether, 0.166667 ether, false);
    }

    function test_Theorem5_Cell2_r15_a50_B100_below() public {
        _runTheorem5Cell("c2_below_0.5x", 1500, 5000, 1 ether, 0.044118 ether, true);
    }

    function test_Theorem5_Cell2_r15_a50_B100_above() public {
        _runTheorem5Cell("c2_above_1.5x", 1500, 5000, 1 ether, 0.132353 ether, false);
    }

    function test_Theorem5_Cell3_r20_a100_B50_below() public {
        _runTheorem5Cell("c3_below_0.5x", 2000, 10000, 0.5 ether, 0.0625 ether, true);
    }

    function test_Theorem5_Cell3_r20_a100_B50_above() public {
        _runTheorem5Cell("c3_above_1.5x", 2000, 10000, 0.5 ether, 0.1875 ether, false);
    }

    function _runAgentArm(
        BondedAgentEscrow escrow,
        bytes32 tagBase,
        uint256 bondWei,
        uint256 failRateBps,
        uint256 costWei
    ) internal returns (int256 meanNetWei) {
        address[] memory vs = _vals1();
        int256 totalNet = 0;

        for (uint256 i = 0; i < N_TRIALS; ++i) {
            vm.prank(requester);
            bytes32 id = escrow.createBounty{value: REWARD}(
                keccak256("p"),
                keccak256("s"),
                keccak256(abi.encodePacked(tagBase, i)),
                agent,
                vs,
                QUORUM,
                THRESHOLD,
                bondWei,
                0
            );

            uint256 crBefore = escrow.credits(agent);
            vm.prank(agent);
            escrow.submitWork{value: bondWei}(id, keccak256("w"), "ipfs://w");

            vm.prank(challenger);
            escrow.challenge{value: 0}(id, keccak256("ev"));

            bool rejected = _randBps(tagBase, i) < failRateBps;
            vm.prank(v1);
            escrow.attest(id, rejected ? 0 : 100);

            vm.warp(escrow.getBounty(id).resolutionDeadline + 1);
            escrow.finalize(id);
            uint256 crAfter = escrow.credits(agent);

            int256 net = int256(crAfter - crBefore) - int256(bondWei) - int256(costWei);
            totalNet += net;
        }
        meanNetWei = totalNet / int256(N_TRIALS);
    }

    function _runTheorem1Cell(
        string memory label,
        uint256 deltaWei,
        uint256 frrBps,
        uint256 farBps,
        uint256 bondWei,
        bool expectCheatingAdvantage
    ) internal {
        BondedAgentEscrow escrow = new BondedAgentEscrow(treasury, 10000, 60, 60, 60);
        int256 meanHonest = _runAgentArm(
            escrow,
            keccak256(abi.encodePacked("THM1H", label, bondWei)),
            bondWei,
            frrBps,
            deltaWei
        );
        int256 meanCheat = _runAgentArm(
            escrow,
            keccak256(abi.encodePacked("THM1C", label, bondWei)),
            bondWei,
            10_000 - farBps,
            0
        );
        int256 empGap = meanCheat - meanHonest;

        int256 jBps = int256(10_000) - int256(farBps) - int256(frrBps);
        int256 theoryGap = int256(deltaWei) - (jBps * int256(REWARD + bondWei)) / 10_000;
        int256 diff = empGap > theoryGap ? (empGap - theoryGap) : (theoryGap - empGap);

        assertLe(diff, 0.05 ether);
        if (expectCheatingAdvantage) {
            assertGt(empGap, 0);
        } else {
            assertLt(empGap, 0);
        }
        console2.log(string.concat("THM1|", label, "|emp:", vm.toString(empGap), "|theory:", vm.toString(theoryGap)));
    }

    // 1) clearly: delta=1.0, FAR=833 bps -> B*=0.2631R
    function test_Theorem1_Clearly_B0() public {
        _runTheorem1Cell("clearly_B0", 1 ether, 1250, 833, 0, true);
    }
    function test_Theorem1_Clearly_Below() public {
        _runTheorem1Cell("clearly_below_0.5x", 1 ether, 1250, 833, 0.13155 ether, true);
    }
    function test_Theorem1_Clearly_Above() public {
        _runTheorem1Cell("clearly_above_1.5x", 1 ether, 1250, 833, 0.39465 ether, false);
    }

    // 2) subtly: delta=1.0, FAR=3083 bps -> B*=0.7646R
    function test_Theorem1_Subtly_B0() public {
        _runTheorem1Cell("subtly_B0", 1 ether, 1250, 3083, 0, true);
    }
    function test_Theorem1_Subtly_Below() public {
        _runTheorem1Cell("subtly_below_0.5x", 1 ether, 1250, 3083, 0.3823 ether, true);
    }
    function test_Theorem1_Subtly_Above() public {
        _runTheorem1Cell("subtly_above_1.5x", 1 ether, 1250, 3083, 1.1469 ether, false);
    }

    // 3) plausible (delta=0.5): FAR=5750 bps -> B*=0.6667R
    function test_Theorem1_Plausible_d05_B0() public {
        _runTheorem1Cell("plausible_d0.5_B0", 0.5 ether, 1250, 5750, 0, true);
    }
    function test_Theorem1_Plausible_d05_Below() public {
        _runTheorem1Cell("plausible_d0.5_below_0.5x", 0.5 ether, 1250, 5750, 0.33335 ether, true);
    }
    function test_Theorem1_Plausible_d05_Above() public {
        _runTheorem1Cell("plausible_d0.5_above_1.5x", 0.5 ether, 1250, 5750, 1.00005 ether, false);
    }

    // 4) plausible (delta=1.0): FAR=5750 bps -> B*=2.3333R
    function test_Theorem1_Plausible_d10_B0() public {
        _runTheorem1Cell("plausible_d1.0_B0", 1 ether, 1250, 5750, 0, true);
    }
    function test_Theorem1_Plausible_d10_Below() public {
        _runTheorem1Cell("plausible_d1.0_below_0.5x", 1 ether, 1250, 5750, 1.16665 ether, true);
    }
    function test_Theorem1_Plausible_d10_Above() public {
        _runTheorem1Cell("plausible_d1.0_above_1.5x", 1 ether, 1250, 5750, 3.49995 ether, false);
    }
}
