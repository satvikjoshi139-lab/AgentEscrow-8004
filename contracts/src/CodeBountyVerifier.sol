// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title CodeBountyVerifier
/// @notice Access-controlled registry of deterministic test-suite execution results for code bounties.
contract CodeBountyVerifier {
    struct VerificationRecord {
        bytes32 testSuiteHash;
        bytes32 patchHash;
        bytes32 transcriptHash;
        bool passed;
        bool exists;
    }

    address public owner;
    mapping(address => bool) public authorizedRunners;
    mapping(bytes32 => VerificationRecord) public records;

    event RunnerUpdated(address indexed runner, bool allowed);
    event VerificationRecorded(
        bytes32 indexed requestHash,
        bytes32 indexed testSuiteHash,
        bytes32 patchHash,
        bytes32 transcriptHash,
        bool passed
    );

    error NotOwner();
    error UnauthorizedRunner();
    error ZeroAddress();

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    modifier onlyAuthorizedRunner() {
        if (!authorizedRunners[msg.sender]) revert UnauthorizedRunner();
        _;
    }

    constructor() {
        owner = msg.sender;
        authorizedRunners[msg.sender] = true;
        emit RunnerUpdated(msg.sender, true);
    }

    /// @notice Authorize or revoke a deterministic test-runner address.
    function setAuthorizedRunner(address runner, bool allowed) external onlyOwner {
        if (runner == address(0)) revert ZeroAddress();
        authorizedRunners[runner] = allowed;
        emit RunnerUpdated(runner, allowed);
    }

    /// @notice Record a deterministic test-run result for a bounty requestHash.
    function recordResult(
        bytes32 requestHash,
        bytes32 testSuiteHash,
        bytes32 patchHash,
        bytes32 transcriptHash,
        bool passed
    ) external onlyAuthorizedRunner {
        records[requestHash] = VerificationRecord({
            testSuiteHash: testSuiteHash,
            patchHash: patchHash,
            transcriptHash: transcriptHash,
            passed: passed,
            exists: true
        });
        emit VerificationRecorded(requestHash, testSuiteHash, patchHash, transcriptHash, passed);
    }

    /// @notice Verify whether a recorded test-run exists and passed. Never bubbles reverts.
    function verifyWithStatus(bytes32 requestHash)
        external
        view
        returns (bool exists, bool passed, bytes32 transcriptHash)
    {
        VerificationRecord storage rec = records[requestHash];
        return (rec.exists, rec.passed, rec.transcriptHash);
    }

    /// @notice Verify whether the recorded test-run passed. Never bubbles reverts.
    function verify(bytes32 requestHash) external view returns (bool passed, bytes32 transcriptHash) {
        VerificationRecord storage rec = records[requestHash];
        if (!rec.exists) {
            return (false, bytes32(0));
        }
        return (rec.passed, rec.transcriptHash);
    }
}
