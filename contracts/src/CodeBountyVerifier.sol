// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title CodeBountyVerifier
/// @notice Stores and verifies deterministic test-suite execution results for code bounties.
contract CodeBountyVerifier {
    struct VerificationRecord {
        bytes32 testSuiteHash;
        bytes32 patchHash;
        bytes32 transcriptHash;
        bool passed;
        bool exists;
    }

    mapping(bytes32 => VerificationRecord) public records;

    event VerificationRecorded(
        bytes32 indexed requestHash,
        bytes32 indexed testSuiteHash,
        bytes32 patchHash,
        bytes32 transcriptHash,
        bool passed
    );

    /// @notice Record a deterministic test-run result for a bounty requestHash.
    function recordResult(
        bytes32 requestHash,
        bytes32 testSuiteHash,
        bytes32 patchHash,
        bytes32 transcriptHash,
        bool passed
    ) external {
        records[requestHash] = VerificationRecord({
            testSuiteHash: testSuiteHash,
            patchHash: patchHash,
            transcriptHash: transcriptHash,
            passed: passed,
            exists: true
        });
        emit VerificationRecorded(requestHash, testSuiteHash, patchHash, transcriptHash, passed);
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
