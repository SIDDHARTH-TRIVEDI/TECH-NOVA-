// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

import {SentinelAccess} from "./SentinelAccess.sol";
import {SentinelContract} from "./SentinelContract.sol";

/// The SHA-256 of an evidence file, registered by an investigator's own wallet. A registration can never be changed.
/// The first EvidenceRegistry stays in use for the automatic records of the platform.
contract EvidenceRegistryV2 is SentinelContract {
    struct Evidence {
        bytes32 sha256Hash;
        address registeredBy;
        uint64 registeredAt;
    }

    bytes32 private immutable role;
    mapping(bytes32 evidenceId => Evidence) private registered;

    event EvidenceRegistered(
        bytes32 indexed evidenceId, bytes32 indexed sha256Hash, address indexed registeredBy, uint64 registeredAt
    );

    error AlreadyRegistered(bytes32 evidenceId);

    constructor(SentinelAccess access_) SentinelContract(access_) {
        role = access_.EVIDENCE_ROLE();
    }

    function registerEvidence(bytes32 evidenceId, bytes32 sha256Hash) external onlyWalletWith(role) {
        _notEmpty(evidenceId);
        _notEmpty(sha256Hash);
        if (registered[evidenceId].registeredAt != 0) revert AlreadyRegistered(evidenceId);
        registered[evidenceId] = Evidence(sha256Hash, msg.sender, uint64(block.timestamp));
        emit EvidenceRegistered(evidenceId, sha256Hash, msg.sender, uint64(block.timestamp));
    }

    /// Reading costs nothing. `matches` is only true for a registered item with exactly this hash.
    function verifyEvidence(bytes32 evidenceId, bytes32 sha256Hash)
        external
        view
        returns (bool isRegistered, bool matches)
    {
        Evidence storage item = registered[evidenceId];
        isRegistered = item.registeredAt != 0;
        matches = isRegistered && item.sha256Hash == sha256Hash;
    }

    /// registeredAt is 0 when the evidence was never registered.
    function getEvidence(bytes32 evidenceId) external view returns (Evidence memory) {
        return registered[evidenceId];
    }

    function isEvidenceRegistered(bytes32 evidenceId) external view returns (bool) {
        return registered[evidenceId].registeredAt != 0;
    }
}
