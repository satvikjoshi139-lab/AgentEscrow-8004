// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {IIdentityRegistryMinimal, IValidationRegistry} from "./interfaces/IValidationRegistry.sol";

/// @title OptimisticValidationAdapter
/// @notice Writes requests/responses (validationRequest before validationResponse) and defensively reads ERC-8004 ValidationRegistry.
contract OptimisticValidationAdapter {
    uint8 public constant MIN_TRUST_SCORE = 50;

    IValidationRegistry public immutable validationRegistry;
    mapping(bytes32 => bool) public latestTrustSignal;
    uint256 public registeredAgentId;
    bool public hasRegisteredAgentId;

    event TrustSignalUpdated(bytes32 indexed requestHash, bool trusted);

    error ZeroRegistryAddress();

    constructor(address _validationRegistry) {
        if (_validationRegistry == address(0)) revert ZeroRegistryAddress();
        validationRegistry = IValidationRegistry(_validationRegistry);
    }

    /// @notice Accept ERC-721 mint from ERC-8004 IdentityRegistry.register().
    function onERC721Received(address, address, uint256, bytes calldata) external pure returns (bytes4) {
        return this.onERC721Received.selector;
    }

    /// @notice Register a validation request on the ERC-8004 registry naming validatorAddress before any response.
    function requestValidation(
        address validatorAddress,
        uint256 agentId,
        string calldata requestURI,
        bytes32 requestHash
    ) public {
        uint256 resolvedAgentId = agentId == 0 ? _ensureRegisteredAgentId() : agentId;
        validationRegistry.validationRequest(validatorAddress, resolvedAgentId, requestURI, requestHash);
    }

    /// @notice Submit a full validation lifecycle by calling validationRequest first (naming this adapter) then validationResponse.
    function submitValidation(
        bytes32 requestHash,
        uint256 agentId,
        uint8 score,
        string calldata requestURI,
        string calldata responseURI,
        bytes32 responseHash,
        bytes32 tag
    ) external {
        requestValidation(address(this), agentId, requestURI, requestHash);
        validationRegistry.validationResponse(requestHash, score, responseURI, responseHash, tag);
    }

    /// @notice Returns true if the ERC-8004 registry reports a non-empty validation status meeting MIN_TRUST_SCORE.
    /// @dev Defensive: returns false if the registry has no code, reverts, returns empty bytes, or returns malformed data.
    function trustSignal(bytes32 requestHash) public view returns (bool) {
        address registry = address(validationRegistry);
        if (registry.code.length == 0) {
            return false;
        }

        (bool ok, bytes memory data) =
            registry.staticcall(abi.encodeCall(IValidationRegistry.getValidationStatus, (requestHash)));
        if (!ok || data.length == 0) {
            return false;
        }

        try this.decodeAndEvaluate(data) returns (bool trusted) {
            return trusted;
        } catch {
            return false;
        }
    }

    /// @notice Evaluates trustSignal(requestHash), caches the result, and emits TrustSignalUpdated.
    function syncTrustSignal(bytes32 requestHash) external returns (bool trusted) {
        trusted = trustSignal(requestHash);
        latestTrustSignal[requestHash] = trusted;
        emit TrustSignalUpdated(requestHash, trusted);
    }

    /// @notice External helper used via try/catch so malformed ABI return data never bubbles a revert.
    function decodeAndEvaluate(bytes calldata data) external pure returns (bool) {
        (address validatorAddress,, uint8 response,,, uint256 lastUpdate) =
            abi.decode(data, (address, uint256, uint8, bytes32, bytes32, uint256));

        if (validatorAddress == address(0) || lastUpdate == 0) {
            return false;
        }
        return response >= MIN_TRUST_SCORE;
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
}
