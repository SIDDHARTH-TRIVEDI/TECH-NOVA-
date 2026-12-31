// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

import {SentinelAccess} from "./SentinelAccess.sol";
import {SentinelContract} from "./SentinelContract.sol";

/// Hashes of threat reports, who registered them, and when they were shared. Never the content or the recipients.
contract ThreatIntelligenceRegistry is SentinelContract {
    enum SharingType { Shared, AccessEnded }

    struct Report {
        bytes32 reportHash;
        address registeredBy;
        uint64 registeredAt;
    }

    struct SharingEvent {
        bytes32 detailHash;
        address recordedBy;
        uint64 recordedAt;
        SharingType sharingType;
    }

    bytes32 private immutable role;
    mapping(bytes32 reportId => Report) private reports;
    mapping(bytes32 reportId => SharingEvent[]) private sharing;
    mapping(bytes32 detailHash => bool) private recorded;

    event ThreatReportRegistered(
        bytes32 indexed reportId, bytes32 indexed reportHash, address indexed registeredBy, uint64 registeredAt
    );
    event ReportSharingRecorded(
        bytes32 indexed reportId, SharingType indexed sharingType, address indexed recordedBy, bytes32 detailHash,
        uint64 recordedAt
    );

    error AlreadyRegistered(bytes32 reportId);
    error AlreadyRecorded(bytes32 detailHash);
    error ReportNotRegistered(bytes32 reportId);
    error NotReportOwner(address wallet);

    constructor(SentinelAccess access_) SentinelContract(access_) {
        role = access_.INTEL_ROLE();
    }

    function registerThreatReport(bytes32 reportId, bytes32 reportHash) external onlyWalletWith(role) {
        _notEmpty(reportId);
        _notEmpty(reportHash);
        if (reports[reportId].registeredAt != 0) revert AlreadyRegistered(reportId);
        reports[reportId] = Report(reportHash, msg.sender, uint64(block.timestamp));
        emit ThreatReportRegistered(reportId, reportHash, msg.sender, uint64(block.timestamp));
    }

    /// Only the wallet that registered a report can record how it was shared.
    function recordSharingEvent(bytes32 reportId, SharingType sharingType, bytes32 detailHash)
        external
        onlyWalletWith(role)
    {
        _notEmpty(detailHash);
        Report storage report = reports[reportId];
        if (report.registeredAt == 0) revert ReportNotRegistered(reportId);
        if (report.registeredBy != msg.sender) revert NotReportOwner(msg.sender);
        if (recorded[detailHash]) revert AlreadyRecorded(detailHash);
        recorded[detailHash] = true;
        sharing[reportId].push(SharingEvent(detailHash, msg.sender, uint64(block.timestamp), sharingType));
        emit ReportSharingRecorded(reportId, sharingType, msg.sender, detailHash, uint64(block.timestamp));
    }

    /// Reading costs nothing. `matches` is only true for a registered report with exactly this hash.
    function verifyThreatReport(bytes32 reportId, bytes32 reportHash)
        external
        view
        returns (bool isRegistered, bool matches)
    {
        Report storage report = reports[reportId];
        isRegistered = report.registeredAt != 0;
        matches = isRegistered && report.reportHash == reportHash;
    }

    /// registeredAt is 0 when the report was never registered.
    function getThreatReport(bytes32 reportId) external view returns (Report memory) {
        return reports[reportId];
    }

    function getSharingHistory(bytes32 reportId) external view returns (SharingEvent[] memory) {
        return sharing[reportId];
    }
}
