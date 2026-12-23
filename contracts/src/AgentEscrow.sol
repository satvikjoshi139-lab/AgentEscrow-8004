// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {IIdentityRegistryMinimal, IValidationRegistry} from "./interfaces/IValidationRegistry.sol";

/// @title AgentEscrow
/// @notice Optimistic escrow for ERC-8004 agent verification bounties on Base Sepolia.
contract AgentEscrow is ReentrancyGuard {
    uint256 public constant CHALLENGE_WINDOW = 24 hours;

    IValidationRegistry public immutable validationRegistry;
    uint256 public registeredAgentId;
    bool public hasRegisteredAgentId;

    struct Bounty {
        address requester;
        address agent;
        uint256 reward;
        bytes32 requestHash;
        uint256 challengeDeadline;
        bool settled;
        bool verified;
    }

    mapping(bytes32 => Bounty) public bounties;

    event BountyCreated(
        bytes32 indexed requestHash,
        address indexed requester,
        address indexed agent,
        uint256 reward,
        uint256 challengeDeadline
    );
    event VerificationSubmitted(
        bytes32 indexed requestHash,
        address indexed verifier,
        uint8 score,
        string responseURI,
        bytes32 responseHash,
        string tag
    );
    event Finalized(bytes32 indexed requestHash, address indexed agent, uint256 reward);
    event Slashed(bytes32 indexed requestHash, address indexed requester, uint256 reward);

    error ZeroReward();
    error InvalidRequestHash();
    error ZeroAgentAddress();
    error ZeroRegistryAddress();
    error BountyAlreadyExists();
    error BountyNotFound();
    error AlreadySettled();
    error AlreadyVerified();
    error NotVerified();
    error ChallengeWindowClosed();
    error ChallengeWindowActive();
    error TransferFailed();

    constructor(address _validationRegistry) {
        if (_validationRegistry == address(0)) revert ZeroRegistryAddress();
        validationRegistry = IValidationRegistry(_validationRegistry);
    }

    /// @notice Accept ERC-721 mint from ERC-8004 IdentityRegistry.register().
    function onERC721Received(address, address, uint256, bytes calldata) external pure returns (bytes4) {
        return this.onERC721Received.selector;
    }

    /// @notice Create a new escrow bounty for a deterministic inference requestHash.
    function createBounty(bytes32 requestHash, address agent) external payable {
        if (msg.value == 0) revert ZeroReward();
        if (requestHash == bytes32(0)) revert InvalidRequestHash();
        if (agent == address(0)) revert ZeroAgentAddress();
        if (bounties[requestHash].requester != address(0)) revert BountyAlreadyExists();

        uint256 deadline = block.timestamp + CHALLENGE_WINDOW;
        bounties[requestHash] = Bounty({
            requester: msg.sender,
            agent: agent,
            reward: msg.value,
            requestHash: requestHash,
            challengeDeadline: deadline,
            settled: false,
            verified: false
        });

        emit BountyCreated(requestHash, msg.sender, agent, msg.value, deadline);
    }

    /// @notice Submit optimistic verification during the active challenge window and record on ERC-8004 registry.
    function submitVerification(
        bytes32 requestHash,
        uint8 score,
        string calldata responseURI,
        bytes32 responseHash,
        string calldata tag
    ) external {
        Bounty storage bounty = bounties[requestHash];
        if (bounty.requester == address(0)) revert BountyNotFound();
        if (bounty.settled) revert AlreadySettled();
        if (block.timestamp > bounty.challengeDeadline) revert ChallengeWindowClosed();
        if (bounty.verified) revert AlreadyVerified();

        bounty.verified = true;

        uint256 agentId = _ensureRegisteredAgentId();
        validationRegistry.validationRequest(address(this), agentId, responseURI, requestHash);
        validationRegistry.validationResponse(requestHash, score, responseURI, responseHash, _encodeTag(tag));

        emit VerificationSubmitted(requestHash, msg.sender, score, responseURI, responseHash, tag);
    }

    /// @notice Finalize a verified bounty after the 24h challenge window expires and pay the agent.
    function finalize(bytes32 requestHash) external nonReentrant {
        Bounty storage bounty = bounties[requestHash];
        if (bounty.requester == address(0)) revert BountyNotFound();
        if (bounty.settled) revert AlreadySettled();
        if (block.timestamp <= bounty.challengeDeadline) revert ChallengeWindowActive();
        if (!bounty.verified) revert NotVerified();

        bounty.settled = true;
        uint256 reward = bounty.reward;
        address agent = bounty.agent;

        (bool ok,) = payable(agent).call{value: reward}("");
        if (!ok) revert TransferFailed();

        emit Finalized(requestHash, agent, reward);
    }

    /// @notice Slash an unsettled bounty during the active challenge window and refund the requester.
    function slash(bytes32 requestHash) external nonReentrant {
        Bounty storage bounty = bounties[requestHash];
        if (bounty.requester == address(0)) revert BountyNotFound();
        if (bounty.settled) revert AlreadySettled();
        if (block.timestamp > bounty.challengeDeadline) revert ChallengeWindowClosed();

        bounty.settled = true;
        uint256 reward = bounty.reward;
        address requester = bounty.requester;

        (bool ok,) = payable(requester).call{value: reward}("");
        if (!ok) revert TransferFailed();

        emit Slashed(requestHash, requester, reward);
    }

    /// @notice Return the full Bounty struct for a requestHash.
    function getBounty(bytes32 requestHash) external view returns (Bounty memory) {
        return bounties[requestHash];
    }

    function _ensureRegisteredAgentId() internal returns (uint256) {
        if (hasRegisteredAgentId) {
            return registeredAgentId;
        }
        try validationRegistry.getIdentityRegistry() returns (address idReg) {
            if (idReg != address(0) && idReg.code.length > 0) {
                uint256 minted = IIdentityRegistryMinimal(idReg).register();
                registeredAgentId = minted;
                hasRegisteredAgentId = true;
                return minted;
            }
        } catch {}
        registeredAgentId = 1;
        hasRegisteredAgentId = true;
        return 1;
    }

    function _encodeTag(string calldata tag) internal pure returns (bytes32) {
        bytes memory raw = bytes(tag);
        if (raw.length == 0) {
            return bytes32(0);
        }
        if (raw.length <= 32) {
            bytes32 packed;
            assembly {
                packed := mload(add(raw, 32))
            }
            return packed;
        }
        return keccak256(raw);
    }
}
