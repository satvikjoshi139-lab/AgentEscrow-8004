// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {IValidationRegistry} from "../src/interfaces/IValidationRegistry.sol";

/// @notice FALLBACK MOCK: In-memory mock of Base Sepolia ERC-8004 ValidationRegistry for isolated Foundry/local fallback tests.
/// @dev Mirrors the real proxy 0x8004C269D0A5647E51E121FeB226200ECE932d55 requirement that validationRequest precedes validationResponse.
contract MockValidationRegistry is IValidationRegistry {
    struct StoredRequest {
        address validatorAddress;
        uint256 agentId;
        string requestURI;
        bool exists;
    }

    struct StoredStatus {
        address validatorAddress;
        uint256 agentId;
        uint8 response;
        bytes32 responseHash;
        bytes32 tag;
        uint256 lastUpdate;
    }

    mapping(bytes32 => StoredRequest) public requests;
    mapping(bytes32 => StoredStatus) public statuses;

    error ValidationRequestRequired();
    error UnauthorizedValidator();

    function validationRequest(
        address validatorAddress,
        uint256 agentId,
        string calldata requestURI,
        bytes32 requestHash
    ) external override {
        requests[requestHash] = StoredRequest({
            validatorAddress: validatorAddress,
            agentId: agentId,
            requestURI: requestURI,
            exists: true
        });
    }

    function validationResponse(
        bytes32 requestHash,
        uint8 response,
        string calldata,
        bytes32 responseHash,
        bytes32 tag
    ) external override {
        StoredRequest memory req = requests[requestHash];
        if (!req.exists) revert ValidationRequestRequired();
        if (msg.sender != req.validatorAddress) revert UnauthorizedValidator();

        statuses[requestHash] = StoredStatus({
            validatorAddress: msg.sender,
            agentId: req.agentId,
            response: response,
            responseHash: responseHash,
            tag: tag,
            lastUpdate: block.timestamp
        });
    }

    function getValidationStatus(bytes32 requestHash)
        external
        view
        override
        returns (
            address validatorAddress,
            uint256 agentId,
            uint8 response,
            bytes32 responseHash,
            bytes32 tag,
            uint256 lastUpdate
        )
    {
        StoredStatus memory s = statuses[requestHash];
        return (s.validatorAddress, s.agentId, s.response, s.responseHash, s.tag, s.lastUpdate);
    }

    function getIdentityRegistry() external view virtual override returns (address) {
        return address(0);
    }
}

/// @notice Mock registry that always reverts on getValidationStatus.
contract RevertingValidationRegistry {
    function getValidationStatus(bytes32) external pure {
        revert("REGISTRY_FAILURE");
    }
}

/// @notice Mock registry that returns empty bytes (0x).
contract EmptyReturnRegistry {
    fallback() external {}
}

/// @notice Mock registry that returns truncated/malformed ABI bytes.
contract MalformedReturnRegistry {
    fallback() external {
        assembly {
            mstore(0x00, 0x1234)
            return(0x00, 0x20)
        }
    }
}

/// @notice Minimal mock IdentityRegistry used to exercise onERC721Received & register() branches in tests.
contract MockIdentityRegistry {
    uint256 public nextId = 1;

    function register() external returns (uint256 agentId) {
        agentId = nextId++;
        (bool ok, bytes memory ret) = msg.sender.call(
            abi.encodeWithSignature(
                "onERC721Received(address,address,uint256,bytes)", msg.sender, address(0), agentId, ""
            )
        );
        require(ok && ret.length >= 4, "ERC721Receiver rejected");
    }
}

/// @notice MockValidationRegistry variant linked to a MockIdentityRegistry.
contract MockValidationRegistryWithIdentity is MockValidationRegistry {
    address public immutable identityReg;

    constructor(address _identityReg) {
        identityReg = _identityReg;
    }

    function getIdentityRegistry() external view override returns (address) {
        return identityReg;
    }
}
