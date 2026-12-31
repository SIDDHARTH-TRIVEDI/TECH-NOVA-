// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

import {SentinelAccess} from "./SentinelAccess.sol";

/// What the SENTINEL CORE contracts share: the list of authorized wallets, and a check for empty values.
abstract contract SentinelContract {
    SentinelAccess public immutable access;

    error NotAuthorized(address wallet, bytes32 role);
    error EmptyValue();

    constructor(SentinelAccess access_) {
        if (address(access_).code.length == 0) revert EmptyValue();
        access = access_;
    }

    modifier onlyWalletWith(bytes32 role) {
        if (!access.hasRole(role, msg.sender)) revert NotAuthorized(msg.sender, role);
        _;
    }

    function _notEmpty(bytes32 value) internal pure {
        if (value == bytes32(0)) revert EmptyValue();
    }
}
