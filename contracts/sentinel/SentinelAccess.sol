// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/// Which wallet may do what, for all SENTINEL CORE contracts. Only the platform's administrator account changes this,
/// after a person proved that they control the wallet and an administrator approved it.
contract SentinelAccess is AccessControl {
    bytes32 public constant EVIDENCE_ROLE = keccak256("EVIDENCE_ROLE");
    bytes32 public constant CUSTODY_ROLE = keccak256("CUSTODY_ROLE");
    bytes32 public constant INCIDENT_ROLE = keccak256("INCIDENT_ROLE");
    bytes32 public constant INTEL_ROLE = keccak256("INTEL_ROLE");

    event WalletRolesSet(address indexed wallet, bool evidence, bool custody, bool incident, bool intel);

    error InvalidWallet();

    constructor(address admin) {
        if (admin == address(0)) revert InvalidWallet();
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
    }

    /// Sets all four roles at once, so one transaction can approve a wallet or withdraw it. All false withdraws it.
    function setWalletRoles(address wallet, bool evidence, bool custody, bool incident, bool intel)
        external
        onlyRole(DEFAULT_ADMIN_ROLE)
    {
        if (wallet == address(0)) revert InvalidWallet();
        _set(EVIDENCE_ROLE, wallet, evidence);
        _set(CUSTODY_ROLE, wallet, custody);
        _set(INCIDENT_ROLE, wallet, incident);
        _set(INTEL_ROLE, wallet, intel);
        emit WalletRolesSet(wallet, evidence, custody, incident, intel);
    }

    function _set(bytes32 role, address wallet, bool allowed) private {
        if (allowed) _grantRole(role, wallet);
        else _revokeRole(role, wallet);
    }
}
