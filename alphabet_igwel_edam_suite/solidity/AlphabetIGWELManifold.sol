// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title AlphabetIGWELManifold
 * @notice Synthesized from edam/alphabet_igwel_manifold.edam (EDAM Studio ECOOP 2026)
 *         Enforces Alphabet Control Manifold invariants + IGWEL DV/STRAP1 MLS & WORM hash chain.
 */
contract AlphabetIGWELManifold {
    enum State {
        INIT,
        HOST_ATTESTED,
        ALTS_BOUND,
        KAJ_APPROVED,
        ZDR_ISOLATED,
        TPI_CLEARED,
        WORM_SEALED
    }

    uint32 public constant BIT_STRAP1         = 1 << 0;
    uint32 public constant BIT_STRAPSO_AUTH   = 1 << 1;
    uint32 public constant BIT_RLI_ALI_CDS    = 1 << 2;
    uint32 public constant BIT_DIFG_SII_SY    = 1 << 3;
    uint32 public constant BIT_GCHQ_ANALYST   = 1 << 4;
    uint32 public constant BIT_JTRIG_DESKTOP  = 1 << 5;
    uint32 public constant BIT_HIGHNOTE_CNE   = 1 << 6;
    uint32 public constant BIT_COPPERHEAD_CNE = 1 << 7;
    uint32 public constant BIT_MI5_NEXUS_BSS  = 1 << 8;
    uint32 public constant BIT_MI6_CADDIS_SIS = 1 << 9;
    uint32 public constant TPI_MASK           = BIT_HIGHNOTE_CNE | BIT_COPPERHEAD_CNE;

    struct SecurityLabel {
        bool dvVetted;
        uint32 compartmentMask;
        uint8 integrityTier;
    }

    struct WormRecord {
        uint64 index;
        uint64 timestamp;
        uint32 srcMask;
        uint32 dstMask;
        bytes32 prevHash;
        bytes32 payloadHash;
        bytes32 nodeHash;
    }

    address public immutable strapsoAuthority;
    address public immutable rliAliCdsGuard;
    State public currentState;

    bytes32 public goldenPcrHash;
    uint32 public minTcbVersion;
    uint64 public altsHighestSeq;
    uint64 public altsReplayBitmap;
    uint32 public moeCapacity;
    uint32 public moeAllocated;
    uint32 public moeDropped;
    bool public kajApproved;
    bool public zdrEnforced;
    bool public tpiCleared;

    bytes32 public currentWormRoot;
    uint64 public wormCount;
    mapping(uint64 => WormRecord) public wormLedger;
    mapping(address => SecurityLabel) public enclaveLabels;

    event HostAttested(address indexed subject, bytes32 pcrHash, uint32 tcbVersion);
    event AltsFrameAccepted(uint64 frameSeq, uint64 highestSeq, uint64 replayBitmap);
    event KajBoundaryApproved(bytes32 justificationHash);
    event TelemetryZeroRetentionEnforced(bool enforced);
    event TpiSandboxAuthorized(address indexed operator, address indexed strapso, bytes32 grantDigest);
    event WormRecordSealed(uint64 indexed index, bytes32 indexed nodeHash, bytes32 prevHash, bytes32 payloadHash);

    modifier onlyRole(uint32 requiredBit) {
        SecurityLabel memory lbl = enclaveLabels[msg.sender];
        require(lbl.dvVetted, "IGWEL: DV vetting required");
        require((lbl.compartmentMask & BIT_STRAP1) != 0, "IGWEL: STRAP1 required");
        require((lbl.compartmentMask & requiredBit) != 0, "IGWEL: Enclave role missing");
        _;
    }

    constructor(
        address _strapsoAuthority,
        address _rliAliCdsGuard,
        bytes32 _goldenPcrHash,
        uint32 _minTcbVersion,
        uint32 _moeCapacity
    ) {
        require(_strapsoAuthority != address(0) && _rliAliCdsGuard != address(0), "IGWEL: zero address");
        strapsoAuthority = _strapsoAuthority;
        rliAliCdsGuard = _rliAliCdsGuard;
        goldenPcrHash = _goldenPcrHash;
        minTcbVersion = _minTcbVersion;
        moeCapacity = _moeCapacity;
        currentState = State.INIT;

        enclaveLabels[_strapsoAuthority] = SecurityLabel(true, BIT_STRAP1 | BIT_STRAPSO_AUTH, 3);
        enclaveLabels[_rliAliCdsGuard] = SecurityLabel(true, BIT_STRAP1 | BIT_RLI_ALI_CDS, 2);
    }

    function registerEnclave(
        address actor,
        bool dvVetted,
        uint32 compartmentMask,
        uint8 integrityTier
    ) external {
        require(msg.sender == strapsoAuthority, "IGWEL: STRAPSO only");
        require(actor != address(0), "IGWEL: zero actor");
        enclaveLabels[actor] = SecurityLabel(dvVetted, compartmentMask, integrityTier);
    }

    function checkMlsFlow(
        SecurityLabel memory subject,
        SecurityLabel memory target,
        bool strapsoCosignedCds
    ) public pure returns (bool) {
        if (!subject.dvVetted || !target.dvVetted) return false;
        if ((subject.compartmentMask & BIT_STRAP1) == 0 || (target.compartmentMask & BIT_STRAP1) == 0) {
            return false;
        }
        if (((target.compartmentMask & TPI_MASK) != 0) && !strapsoCosignedCds) {
            return false;
        }
        bool subsetPreserved = ((subject.compartmentMask & target.compartmentMask) == subject.compartmentMask);
        if (!subsetPreserved && !strapsoCosignedCds) {
            return false;
        }
        return subject.integrityTier >= target.integrityTier;
    }

    function attestHost(
        bytes32 currentBootPcr,
        bytes32 sessionNonce,
        bytes32 expectedNonce,
        uint32 tcbVersion
    ) external onlyRole(BIT_GCHQ_ANALYST) {
        require(currentState == State.INIT, "EDAM: invalid state");
        require(currentBootPcr == goldenPcrHash, "ACM: PCR mismatch");
        require(sessionNonce == expectedNonce, "ACM: Nonce mismatch");
        require(tcbVersion >= minTcbVersion, "ACM: TCB version rollback");

        currentState = State.HOST_ATTESTED;
        emit HostAttested(msg.sender, currentBootPcr, tcbVersion);
    }

    function verifyAltsFrame(uint64 frameSeq, bool loasCertValid) external onlyRole(BIT_RLI_ALI_CDS) {
        require(
            currentState == State.HOST_ATTESTED || currentState == State.ALTS_BOUND,
            "EDAM: invalid state"
        );
        require(loasCertValid, "ALTS: invalid LOAS cert");

        if (frameSeq > altsHighestSeq) {
            uint64 diff = frameSeq - altsHighestSeq;
            if (diff < 64) {
                altsReplayBitmap = (altsReplayBitmap << diff) | uint64(1);
            } else {
                altsReplayBitmap = uint64(1);
            }
            altsHighestSeq = frameSeq;
        } else {
            uint64 diff = altsHighestSeq - frameSeq;
            require(diff < 64, "ALTS: frame outside replay window");
            uint64 bit = uint64(1) << diff;
            require((altsReplayBitmap & bit) == 0, "ALTS: duplicate replay frame");
            altsReplayBitmap |= bit;
        }

        currentState = State.ALTS_BOUND;
        emit AltsFrameAccepted(frameSeq, altsHighestSeq, altsReplayBitmap);
    }

    function approveKajBoundary(
        string calldata justificationCode,
        bool sovereignPolicyAllows,
        bool ekmRemoteApproved
    ) external {
        require(msg.sender == strapsoAuthority, "IGWEL: STRAPSO only");
        require(currentState == State.ALTS_BOUND, "EDAM: invalid state");
        require(sovereignPolicyAllows && ekmRemoteApproved, "KAJ: sovereign policy/EKM denied");

        bytes32 codeHash = keccak256(bytes(justificationCode));
        require(
            codeHash == keccak256("CUSTOMER_INITIATED_ACCESS") ||
            codeHash == keccak256("GOOGLE_INITIATED_SYSTEM_OPERATION"),
            "KAJ: invalid justification code"
        );

        kajApproved = true;
        currentState = State.KAJ_APPROVED;
        emit KajBoundaryApproved(codeHash);
    }

    function enforceTelemetryIsolation(
        bool isUnpaidTier,
        bool storeParamFalse,
        bool groundingSearchActive,
        bool abuseExceptionApproved
    ) external onlyRole(BIT_DIFG_SII_SY) {
        require(currentState == State.KAJ_APPROVED, "EDAM: invalid state");
        require(!isUnpaidTier, "ZDR: unpaid tier prohibited");
        require(storeParamFalse && !groundingSearchActive && abuseExceptionApproved, "ZDR: isolation predicates failed");

        zdrEnforced = true;
        currentState = State.ZDR_ISOLATED;
        emit TelemetryZeroRetentionEnforced(true);
    }

    function dispatchMoeToken() external onlyRole(BIT_GCHQ_ANALYST) returns (bool) {
        require(
            currentState == State.ZDR_ISOLATED || currentState == State.TPI_CLEARED,
            "EDAM: invalid state"
        );
        if (moeAllocated < moeCapacity) {
            moeAllocated += 1;
            return true;
        }
        moeDropped += 1;
        return false;
    }

    function authorizeTpiSandbox(address operator, bytes32 grantDigest) external {
        require(msg.sender == strapsoAuthority, "IGWEL: STRAPSO cosign required");
        require(currentState == State.ZDR_ISOLATED, "EDAM: invalid state");
        require(operator != address(0) && operator != strapsoAuthority, "IGWEL: TPI requires distinct operator");
        require(enclaveLabels[operator].dvVetted, "IGWEL: operator not DV vetted");

        tpiCleared = true;
        currentState = State.TPI_CLEARED;
        emit TpiSandboxAuthorized(operator, msg.sender, grantDigest);
    }

    function sealWormRecord(
        uint32 srcMask,
        uint32 dstMask,
        bytes32 payloadHash
    ) external onlyRole(BIT_RLI_ALI_CDS) returns (bytes32) {
        require(
            currentState == State.ZDR_ISOLATED || currentState == State.TPI_CLEARED,
            "EDAM: invalid state"
        );
        require(zdrEnforced && kajApproved && payloadHash != bytes32(0), "WORM: preconditions unmet");
        if ((dstMask & TPI_MASK) != 0) {
            require(tpiCleared, "IGWEL: TPI clearance required for CNE target");
        }

        bytes32 prev = currentWormRoot;
        bytes32 nodeHash = sha256(abi.encodePacked(wormCount, uint64(block.timestamp), prev, payloadHash));
        wormLedger[wormCount] = WormRecord({
            index: wormCount,
            timestamp: uint64(block.timestamp),
            srcMask: srcMask,
            dstMask: dstMask,
            prevHash: prev,
            payloadHash: payloadHash,
            nodeHash: nodeHash
        });
        currentWormRoot = nodeHash;
        uint64 sealedIdx = wormCount;
        wormCount += 1;
        currentState = State.WORM_SEALED;

        emit WormRecordSealed(sealedIdx, nodeHash, prev, payloadHash);
        return nodeHash;
    }
}
