// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

import {EvidenceRegistryV2} from "./EvidenceRegistryV2.sol";
import {SentinelAccess} from "./SentinelAccess.sol";
import {SentinelContract} from "./SentinelContract.sol";

/// Custody events of registered evidence. Entries are only ever added. Each one names the hash of the entry before it.
/// The hash covers the full signed event, which stays in the platform's database.
contract ChainOfCustody is SentinelContract {
    enum EventType { Registered, Accessed, Transferred, Reviewed, Verified, StatusUpdated }

    struct CustodyEvent {
        bytes32 eventHash;
        address recordedBy;
        uint64 recordedAt;
        EventType eventType;
    }

    uint256 public constant MAX_BATCH = 50;
    EvidenceRegistryV2 public immutable registry;
    bytes32 private immutable role;
    mapping(bytes32 evidenceId => CustodyEvent[]) private history;
    mapping(bytes32 eventHash => bool) private recorded;

    event CustodyEventRecorded(
        bytes32 indexed evidenceId, EventType indexed eventType, address indexed recordedBy, bytes32 eventHash,
        bytes32 previousEventHash, uint64 recordedAt
    );

    error EvidenceNotRegistered(bytes32 evidenceId);
    error AlreadyRecorded(bytes32 eventHash);
    error InvalidBatch();

    constructor(SentinelAccess access_, EvidenceRegistryV2 registry_) SentinelContract(access_) {
        if (address(registry_).code.length == 0) revert EmptyValue();
        registry = registry_;
        role = access_.CUSTODY_ROLE();
    }

    function recordCustodyEvent(bytes32 evidenceId, EventType eventType, bytes32 eventHash)
        external
        onlyWalletWith(role)
    {
        _requireRegistered(evidenceId);
        _record(evidenceId, eventType, eventHash);
    }

    /// Several events of one evidence item, in order, with a single signature.
    function recordCustodyEvents(bytes32 evidenceId, EventType[] calldata eventTypes, bytes32[] calldata eventHashes)
        external
        onlyWalletWith(role)
    {
        uint256 count = eventTypes.length;
        if (count == 0 || count > MAX_BATCH || count != eventHashes.length) revert InvalidBatch();
        _requireRegistered(evidenceId);
        for (uint256 i = 0; i < count; ++i) _record(evidenceId, eventTypes[i], eventHashes[i]);
    }

    function getCustodyHistory(bytes32 evidenceId) external view returns (CustodyEvent[] memory) {
        return history[evidenceId];
    }

    function isEventRecorded(bytes32 eventHash) external view returns (bool) {
        return recorded[eventHash];
    }

    function _requireRegistered(bytes32 evidenceId) private view {
        if (!registry.isEvidenceRegistered(evidenceId)) revert EvidenceNotRegistered(evidenceId);
    }

    function _record(bytes32 evidenceId, EventType eventType, bytes32 eventHash) private {
        _notEmpty(eventHash);
        if (recorded[eventHash]) revert AlreadyRecorded(eventHash);
        recorded[eventHash] = true;
        CustodyEvent[] storage events = history[evidenceId];
        bytes32 previous = events.length == 0 ? bytes32(0) : events[events.length - 1].eventHash;
        events.push(CustodyEvent(eventHash, msg.sender, uint64(block.timestamp), eventType));
        emit CustodyEventRecorded(evidenceId, eventType, msg.sender, eventHash, previous, uint64(block.timestamp));
    }
}
