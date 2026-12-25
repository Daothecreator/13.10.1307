// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title AlphabetIGWELManifold
 * @notice MLS Security Lattice and Cross-Domain Guard registry for IGWEL STRAP Tier 1 enclaves.
 *         Enforces Bell-LaPadula confidentiality dominance and STRAPSO co-signed downgrade grants.
 */
contract AlphabetIGWELManifold {
    struct SecurityLabel {
        bool dvCleared;
        uint32 compartmentMask;
        uint8 strapTier;
    }

    address public immutable strapsoAuthority;
    address public immutable rliAliCdsGuard;

    mapping(address => SecurityLabel) private _enclaveLabels;

    event EnclaveRegistered(
        address indexed enclave,
        bool dvCleared,
        uint32 compartmentMask,
        uint8 strapTier
    );

    error UnauthorizedAuthority(address caller);
    error ZeroAddress();
    error InvalidStrapTier(uint8 tier);

    modifier onlyStrapso() {
        if (msg.sender != strapsoAuthority) revert UnauthorizedAuthority(msg.sender);
        _;
    }

    constructor(address _strapsoAuthority, address _rliAliCdsGuard) {
        if (_strapsoAuthority == address(0) || _rliAliCdsGuard == address(0)) {
            revert ZeroAddress();
        }
        strapsoAuthority = _strapsoAuthority;
        rliAliCdsGuard = _rliAliCdsGuard;
    }

    function registerEnclave(
        address enclave,
        bool dvCleared,
        uint32 compartmentMask,
        uint8 strapTier
    ) external onlyStrapso {
        if (enclave == address(0)) revert ZeroAddress();
        if (strapTier > 3) revert InvalidStrapTier(strapTier);
        _enclaveLabels[enclave] = SecurityLabel({
            dvCleared: dvCleared,
            compartmentMask: compartmentMask,
            strapTier: strapTier
        });
        emit EnclaveRegistered(enclave, dvCleared, compartmentMask, strapTier);
    }

    function enclaveLabels(address enclave)
        external
        view
        returns (bool dvCleared, uint32 compartmentMask, uint8 strapTier)
    {
        SecurityLabel memory lbl = _enclaveLabels[enclave];
        return (lbl.dvCleared, lbl.compartmentMask, lbl.strapTier);
    }

    /**
     * @notice Evaluates MLS dominance: Label(s) <= Label(t) OR explicit STRAPSO co-signature.
     *         Dominance requires:
     *           1. Both subject and target hold DV clearance (or target dominates DV: !s.dv || t.dv)
     *           2. Subject compartment bitmask is a subset of target bitmask: (sMask & tMask) == sMask
     *           3. Subject STRAP tier <= Target STRAP tier
     */
    function checkMlsFlow(
        SecurityLabel memory sLbl,
        SecurityLabel memory tLbl,
        bool strapsoCosigned
    ) external pure returns (bool) {
        if (strapsoCosigned) {
            return true;
        }
        bool dvDominates = (!sLbl.dvCleared) || tLbl.dvCleared;
        bool maskSubset = (sLbl.compartmentMask & tLbl.compartmentMask) == sLbl.compartmentMask;
        bool tierDominates = sLbl.strapTier <= tLbl.strapTier;
        return dvDominates && maskSubset && tierDominates;
    }
}
