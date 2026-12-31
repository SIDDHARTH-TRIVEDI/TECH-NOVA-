// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

import {SentinelAccess} from "./SentinelAccess.sol";
import {SentinelContract} from "./SentinelContract.sol";

/// Hashes of incident records. Every change adds a version. Earlier versions can never be changed or removed.
/// The hash includes a secret random value, so nobody can guess the content of an incident from it.
contract IncidentRegistry is SentinelContract {
    struct Version {
        bytes32 snapshotHash;
        address recordedBy;
        uint64 recordedAt;
    }

    bytes32 private immutable role;
    mapping(bytes32 incidentId => Version[]) private versions;

    event IncidentRegistered(bytes32 indexed incidentId, address indexed recordedBy, bytes32 snapshotHash, uint64 recordedAt);
    event IncidentUpdated(
        bytes32 indexed incidentId, address indexed recordedBy, uint256 version, bytes32 snapshotHash,
        bytes32 previousHash, uint64 recordedAt
    );

    error AlreadyRegistered(bytes32 incidentId);
    error IncidentNotRegistered(bytes32 incidentId);
    error NothingChanged(bytes32 incidentId);

    constructor(SentinelAccess access_) SentinelContract(access_) {
        role = access_.INCIDENT_ROLE();
    }

    function registerIncident(bytes32 incidentId, bytes32 snapshotHash) external onlyWalletWith(role) {
        _notEmpty(incidentId);
        _notEmpty(snapshotHash);
        if (versions[incidentId].length != 0) revert AlreadyRegistered(incidentId);
        versions[incidentId].push(Version(snapshotHash, msg.sender, uint64(block.timestamp)));
        emit IncidentRegistered(incidentId, msg.sender, snapshotHash, uint64(block.timestamp));
    }

    function recordIncidentUpdate(bytes32 incidentId, bytes32 snapshotHash) external onlyWalletWith(role) {
        _notEmpty(snapshotHash);
        Version[] storage all = versions[incidentId];
        uint256 count = all.length;
        if (count == 0) revert IncidentNotRegistered(incidentId);
        bytes32 previous = all[count - 1].snapshotHash;
        if (previous == snapshotHash) revert NothingChanged(incidentId);
        all.push(Version(snapshotHash, msg.sender, uint64(block.timestamp)));
        emit IncidentUpdated(incidentId, msg.sender, count + 1, snapshotHash, previous, uint64(block.timestamp));
    }

    /// Version 1 is the registration. An incident that was never registered has no versions.
    function getIncidentHistory(bytes32 incidentId) external view returns (Version[] memory) {
        return versions[incidentId];
    }
}
