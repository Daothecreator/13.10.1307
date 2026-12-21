// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./AlphabetIGWELManifold.sol";

/**
 * @title STRAP1EnclaveNetwork
 * @notice Synthesized from edam/igwel_strap1_enclave_network.edam (EDAM Studio --mode 3 --net)
 *         Mediates cross-domain routing across RLI/ALI LAN Interconnect with STRAPSO grants.
 */
contract STRAP1EnclaveNetwork {
    AlphabetIGWELManifold public immutable manifold;

    struct CrossDomainRoute {
        uint64 routeId;
        address subject;
        address target;
        bool strapsoCosigned;
        bytes32 payloadHash;
        bytes32 wormReceiptHash;
        bool allowed;
    }

    uint64 public routeCount;
    mapping(uint64 => CrossDomainRoute) public routes;

    event CrossDomainEvaluated(
        uint64 indexed routeId,
        address indexed subject,
        address indexed target,
        bool allowed,
        bytes32 wormReceiptHash
    );

    constructor(address _manifold) {
        require(_manifold != address(0), "IGWEL: zero manifold");
        manifold = AlphabetIGWELManifold(_manifold);
    }

    function routeCrossDomain(
        address subject,
        address target,
        bool strapsoCosigned,
        bytes32 payloadHash
    ) external returns (bool allowed, bytes32 receiptHash) {
        require(msg.sender == manifold.rliAliCdsGuard(), "CDS: RLI/ALI Guard only");
        require(payloadHash != bytes32(0), "CDS: empty payload");

        (bool sDv, uint32 sMask, uint8 sTier) = manifold.enclaveLabels(subject);
        (bool tDv, uint32 tMask, uint8 tTier) = manifold.enclaveLabels(target);

        AlphabetIGWELManifold.SecurityLabel memory sLbl = AlphabetIGWELManifold.SecurityLabel(sDv, sMask, sTier);
        AlphabetIGWELManifold.SecurityLabel memory tLbl = AlphabetIGWELManifold.SecurityLabel(tDv, tMask, tTier);

        allowed = manifold.checkMlsFlow(sLbl, tLbl, strapsoCosigned);
        receiptHash = sha256(abi.encodePacked(routeCount, subject, target, sMask, tMask, allowed, payloadHash));

        routes[routeCount] = CrossDomainRoute({
            routeId: routeCount,
            subject: subject,
            target: target,
            strapsoCosigned: strapsoCosigned,
            payloadHash: payloadHash,
            wormReceiptHash: receiptHash,
            allowed: allowed
        });

        emit CrossDomainEvaluated(routeCount, subject, target, allowed, receiptHash);
        routeCount += 1;
    }
}
