// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

/// Stores one SHA-256 per evidence item. A record can never be changed or removed.
contract EvidenceRegistry {
    address public immutable owner;

    struct Record {
        bytes32 sha256Hash;
        uint64 recordedAt;
        uint64 blockNumber;
    }

    mapping(bytes32 => Record) private records;

    event EvidenceRecorded(bytes32 indexed evidenceId, bytes32 sha256Hash, uint64 recordedAt);

    error NotOwner();
    error AlreadyRecorded();

    constructor() {
        owner = msg.sender;
    }

    function record(bytes32 evidenceId, bytes32 sha256Hash) external {
        if (msg.sender != owner) revert NotOwner();
        if (records[evidenceId].recordedAt != 0) revert AlreadyRecorded();
        records[evidenceId] = Record(sha256Hash, uint64(block.timestamp), uint64(block.number));
        emit EvidenceRecorded(evidenceId, sha256Hash, uint64(block.timestamp));
    }

    /// recordedAt is 0 when the evidence was never recorded.
    function get(bytes32 evidenceId)
        external
        view
        returns (bytes32 sha256Hash, uint64 recordedAt, uint64 blockNumber)
    {
        Record storage item = records[evidenceId];
        return (item.sha256Hash, item.recordedAt, item.blockNumber);
    }
}
