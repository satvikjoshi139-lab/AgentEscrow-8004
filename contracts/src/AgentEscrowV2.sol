// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {CodeBountyVerifier} from "./CodeBountyVerifier.sol";

/// @title AgentEscrowV2
/// @notice Hardened code-bounty escrow closing S1–S9 with bonded roles, signed verdicts, and J=1 test adjudication.
contract AgentEscrowV2 is ReentrancyGuard {
    using ECDSA for bytes32;

    uint8 public constant THRESHOLD = 80;
    uint256 public constant T_V = 1 hours;
    uint256 public constant GRACE = 30 minutes;
    uint256 public constant T_C = 1 hours;
    uint256 public constant T_F = 30 days;

    uint256 public immutable B_V_MIN;
    uint256 public immutable B_A_MIN;
    uint256 public immutable B_R_MIN;
    uint256 public immutable B_C_MIN;

    CodeBountyVerifier public immutable verifierContract;

    struct VerifierInfo {
        uint256 bond;
        bool active;
    }

    struct Bounty {
        address requester;
        address agent;
        uint256 reward;
        uint256 bondR;
        uint256 bondA;
        bytes32 testSuiteHash;
        bytes32 deliveredHash;
        bytes32 lastOutputHash;
        uint8 score;
        uint256 verdictCount;
        uint256 verdictDeadline;
        uint256 challengeDeadline;
        uint256 finalizedAt;
        address lastVerifier;
        bool claimed;
        bool delivered;
        bool disputed;
        bool settled;
        bool lastPassed;
        bool fraudClaimed;
    }

    mapping(address => VerifierInfo) public verifiers;
    mapping(bytes32 => Bounty) internal bounties;
    mapping(address => mapping(uint256 => bool)) public usedVerdictNonce;

    event BountyCreated(bytes32 indexed requestHash, address indexed requester, address indexed agent, uint256 reward, bytes32 testSuiteHash);
    event BountyClaimed(bytes32 indexed requestHash, address indexed agent, uint256 bondA);
    event PatchDelivered(bytes32 indexed requestHash, bytes32 patchHash);
    event VerdictSubmitted(bytes32 indexed requestHash, address indexed verifier, uint8 score, bytes32 outputHash);
    event DisputeOpened(bytes32 indexed requestHash, address indexed challenger, bool upheld);
    event BountyFinalized(bytes32 indexed requestHash, address indexed agent, uint256 payout);
    event BountyCancelled(bytes32 indexed requestHash, address indexed requester);
    event BountyRefunded(bytes32 indexed requestHash, address indexed requester);
    event FraudProven(bytes32 indexed requestHash, address indexed challenger, uint256 recovery);

    error InvalidAgent();
    error InsufficientBond();
    error BountyAlreadyExists();
    error BountyNotFound();
    error NotAgent();
    error AlreadyClaimed();
    error NotClaimed();
    error AlreadyDelivered();
    error NotDelivered();
    error AlreadySettled();
    error UnregisteredVerifier();
    error RoleConflict();
    error NonceUsed();
    error ScoreBelowThreshold();
    error OutputHashMismatch();
    error DisputeOpen();
    error ChallengeWindowActive();
    error NoVerdict();
    error VerdictWindowActive();
    error FraudWindowClosed();
    error FraudNotProven();
    error AlreadyFraudClaimed();
    error ResultNotRecorded();
    error CannotRefund();
    error TransferFailed();

    constructor(
        address _verifierContract,
        uint256 _minBondV,
        uint256 _minBondA,
        uint256 _minBondR,
        uint256 _minBondC
    ) {
        verifierContract = CodeBountyVerifier(_verifierContract);
        B_V_MIN = _minBondV;
        B_A_MIN = _minBondA;
        B_R_MIN = _minBondR;
        B_C_MIN = _minBondC;
    }

    function registerVerifier() external payable {
        if (msg.value < B_V_MIN) revert InsufficientBond();
        verifiers[msg.sender].bond += msg.value;
        verifiers[msg.sender].active = true;
    }

    function createBounty(
        bytes32 promptHash,
        uint256 nonce,
        bytes32 testSuiteHash,
        address agent,
        uint256 reward
    ) external payable returns (bytes32 requestHash) {
        if (agent == address(0) || agent == msg.sender) revert InvalidAgent();
        if (reward == 0 || msg.value < reward + B_R_MIN) revert InsufficientBond();

        requestHash = keccak256(abi.encode(promptHash, msg.sender, nonce, block.chainid, testSuiteHash));
        if (bounties[requestHash].requester != address(0)) revert BountyAlreadyExists();

        bounties[requestHash] = Bounty({
            requester: msg.sender,
            agent: agent,
            reward: reward,
            bondR: msg.value - reward,
            bondA: 0,
            testSuiteHash: testSuiteHash,
            deliveredHash: bytes32(0),
            lastOutputHash: bytes32(0),
            score: 0,
            verdictCount: 0,
            verdictDeadline: block.timestamp + T_V,
            challengeDeadline: 0,
            finalizedAt: 0,
            lastVerifier: address(0),
            claimed: false,
            delivered: false,
            disputed: false,
            settled: false,
            lastPassed: false,
            fraudClaimed: false
        });

        emit BountyCreated(requestHash, msg.sender, agent, reward, testSuiteHash);
    }

    function claim(bytes32 requestHash) external payable {
        Bounty storage b = bounties[requestHash];
        if (b.requester == address(0)) revert BountyNotFound();
        if (msg.sender != b.agent) revert NotAgent();
        if (b.claimed) revert AlreadyClaimed();
        if (msg.value < B_A_MIN) revert InsufficientBond();

        b.claimed = true;
        b.bondA = msg.value;
        emit BountyClaimed(requestHash, msg.sender, msg.value);
    }

    function deliver(bytes32 requestHash, bytes32 patchHash) external {
        Bounty storage b = bounties[requestHash];
        if (b.requester == address(0)) revert BountyNotFound();
        if (msg.sender != b.agent) revert NotAgent();
        if (!b.claimed) revert NotClaimed();
        if (b.delivered) revert AlreadyDelivered();

        b.delivered = true;
        b.deliveredHash = patchHash;
        emit PatchDelivered(requestHash, patchHash);
    }

    function submitVerdict(
        bytes32 requestHash,
        bytes32 outputHash,
        uint8 score,
        uint256 nonce,
        bytes calldata sig
    ) external {
        Bounty storage b = bounties[requestHash];
        if (b.requester == address(0)) revert BountyNotFound();
        if (b.settled) revert AlreadySettled();
        if (!b.delivered) revert NotDelivered();

        bytes32 digest = keccak256(abi.encodePacked("\x19Ethereum Signed Message:\n32", keccak256(abi.encode(requestHash, outputHash, score, nonce))));
        address signer = digest.recover(sig);

        if (!verifiers[signer].active) revert UnregisteredVerifier();
        if (signer == b.requester || signer == b.agent) revert RoleConflict();
        if (usedVerdictNonce[signer][nonce]) revert NonceUsed();
        usedVerdictNonce[signer][nonce] = true;

        bool passed = score >= THRESHOLD;
        if (b.verdictCount > 0 && (passed != b.lastPassed || outputHash != b.lastOutputHash)) {
            b.disputed = true;
        } else {
            b.score = score;
            b.lastOutputHash = outputHash;
            b.lastPassed = passed;
            b.lastVerifier = signer;
            b.challengeDeadline = block.timestamp + T_C;
        }
        b.verdictCount += 1;

        emit VerdictSubmitted(requestHash, signer, score, outputHash);
    }

    function openDispute(bytes32 requestHash) external payable nonReentrant {
        Bounty storage b = bounties[requestHash];
        if (b.requester == address(0)) revert BountyNotFound();
        if (b.settled) revert AlreadySettled();
        if (!b.delivered) revert NotDelivered();
        if (msg.value < B_C_MIN) revert InsufficientBond();

        (bool exists, bool passed,) = _safeVerifyWithStatus(requestHash);
        if (!exists) revert ResultNotRecorded();

        if (!passed) {
            // Upheld: agent loses bondA (split 50/50 challenger + requester); challenger gets bondC back; requester gets reward + bondR
            b.settled = true;
            b.disputed = true;
            uint256 halfA = b.bondA / 2;
            uint256 remA = b.bondA - halfA;

            _safeTransfer(msg.sender, msg.value + halfA);
            _safeTransfer(b.requester, b.reward + b.bondR + remA);
            emit DisputeOpened(requestHash, msg.sender, true);
        } else {
            // Rejected: challenger loses bondC to agent
            b.disputed = false;
            _safeTransfer(b.agent, msg.value);
            emit DisputeOpened(requestHash, msg.sender, false);
        }
    }

    function finalize(bytes32 requestHash) external nonReentrant {
        Bounty storage b = bounties[requestHash];
        if (b.requester == address(0)) revert BountyNotFound();
        if (b.settled) revert AlreadySettled();
        if (b.verdictCount == 0) revert NoVerdict();
        if (b.disputed) revert DisputeOpen();
        if (b.score < THRESHOLD) revert ScoreBelowThreshold();
        if (b.lastOutputHash != b.deliveredHash) revert OutputHashMismatch();
        if (block.timestamp < b.challengeDeadline) revert ChallengeWindowActive();

        b.settled = true;
        b.finalizedAt = block.timestamp;

        uint256 agentPayout = b.reward + b.bondA;
        _safeTransfer(b.agent, agentPayout);
        _safeTransfer(b.requester, b.bondR);

        emit BountyFinalized(requestHash, b.agent, agentPayout);
    }

    function cancel(bytes32 requestHash) external nonReentrant {
        Bounty storage b = bounties[requestHash];
        if (b.requester == address(0)) revert BountyNotFound();
        if (b.settled) revert AlreadySettled();
        if (b.verdictCount > 0) revert VerdictWindowActive();
        if (block.timestamp <= b.verdictDeadline + GRACE) revert VerdictWindowActive();

        b.settled = true;
        _safeTransfer(b.requester, b.reward + b.bondR);
        if (b.bondA > 0) {
            _safeTransfer(b.agent, b.bondA);
        }

        emit BountyCancelled(requestHash, b.requester);
    }

    /// @notice Refund requester and return agent bond when a delivered bounty has a failing or disputed verdict after T_C.
    function refundDisputedOrFailed(bytes32 requestHash) external nonReentrant {
        Bounty storage b = bounties[requestHash];
        if (b.requester == address(0)) revert BountyNotFound();
        if (b.settled) revert AlreadySettled();
        if (b.verdictCount == 0) revert NoVerdict();
        if (b.lastPassed && !b.disputed) revert CannotRefund();
        if (block.timestamp < b.challengeDeadline) revert ChallengeWindowActive();

        b.settled = true;
        _safeTransfer(b.requester, b.reward + b.bondR);
        if (b.bondA > 0) {
            _safeTransfer(b.agent, b.bondA);
        }

        emit BountyRefunded(requestHash, b.requester);
    }

    function submitFraudProof(bytes32 requestHash) external nonReentrant {
        Bounty storage b = bounties[requestHash];
        if (b.requester == address(0)) revert BountyNotFound();
        if (!b.settled || b.finalizedAt == 0) revert NoVerdict();
        if (b.fraudClaimed) revert AlreadyFraudClaimed();
        if (block.timestamp > b.finalizedAt + T_F) revert FraudWindowClosed();

        (bool exists, bool passed,) = _safeVerifyWithStatus(requestHash);
        if (!exists) revert ResultNotRecorded();
        if (passed) revert FraudNotProven();

        b.fraudClaimed = true;
        uint256 vBond = verifiers[b.lastVerifier].bond;
        uint256 recovery = vBond / 2;
        if (recovery > 0) {
            verifiers[b.lastVerifier].bond -= recovery;
            _safeTransfer(msg.sender, recovery);
        }

        emit FraudProven(requestHash, msg.sender, recovery);
    }

    function _safeVerifyWithStatus(bytes32 requestHash)
        internal
        view
        returns (bool exists, bool passed, bytes32 transcriptHash)
    {
        try verifierContract.verifyWithStatus(requestHash) returns (bool e, bool p, bytes32 t) {
            return (e, p, t);
        } catch {
            return (false, false, bytes32(0));
        }
    }

    function _safeTransfer(address to, uint256 amount) internal {
        if (amount == 0) return;
        (bool ok,) = payable(to).call{value: amount}("");
        if (!ok) revert TransferFailed();
    }
}
