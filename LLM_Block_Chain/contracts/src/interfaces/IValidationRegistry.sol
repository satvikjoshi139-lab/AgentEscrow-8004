// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title IIdentityRegistryMinimal
/// @notice Minimal ERC-8004 IdentityRegistry surface used to obtain an agentId when registering validation requests.
interface IIdentityRegistryMinimal {
    function register() external returns (uint256 agentId);
}

/// @title IValidationRegistry
/// @notice ERC-8004 Validation Registry interface matching Base Sepolia proxy 0x8004C269D0A5647E51E121FeB226200ECE932d55.
interface IValidationRegistry {
    /// @notice Register a validation request naming the authorized validator for an agentId.
    /// @dev Selector: 0xaaf400c4
    function validationRequest(
        address validatorAddress,
        uint256 agentId,
        string calldata requestURI,
        bytes32 requestHash
    ) external;

    /// @notice Record a validation response for a previously requested requestHash.
    /// @dev Selector: 0x30e5993a (tag is bytes32 on Base Sepolia).
    function validationResponse(
        bytes32 requestHash,
        uint8 response,
        string calldata responseURI,
        bytes32 responseHash,
        bytes32 tag
    ) external;

    /// @notice Read the latest validation status for a given request hash.
    /// @dev Selector: 0xff2febfc
    function getValidationStatus(bytes32 requestHash)
        external
        view
        returns (
            address validatorAddress,
            uint256 agentId,
            uint8 response,
            bytes32 responseHash,
            bytes32 tag,
            uint256 lastUpdate
        );

    /// @notice Return the linked ERC-8004 IdentityRegistry address (address(0) for standalone mocks).
    function getIdentityRegistry() external view returns (address);
}
