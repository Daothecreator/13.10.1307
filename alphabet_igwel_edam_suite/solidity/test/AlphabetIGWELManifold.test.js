const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("AlphabetIGWELManifold & STRAP1EnclaveNetwork (EDAM Studio Verification)", function () {
  it("enforces full EDAM state transitions, MLS lattice, TPI dual-custody, ALTS replay, and WORM sealing", async function () {
    const [strapso, cdsGuard, gchq, difg, highnote, mi5, mi6] = await ethers.getSigners();
    const goldenPcr = ethers.keccak256(ethers.toUtf8Bytes("PCR_GOLDEN_BOOT_V5"));
    const nonce = ethers.keccak256(ethers.toUtf8Bytes("SESSION_NONCE_0x5A"));

    const Manifold = await ethers.getContractFactory("AlphabetIGWELManifold");
    const manifold = await Manifold.deploy(strapso.address, cdsGuard.address, goldenPcr, 4, 2);
    await manifold.waitForDeployment();

    const Network = await ethers.getContractFactory("STRAP1EnclaveNetwork");
    const network = await Network.deploy(await manifold.getAddress());
    await network.waitForDeployment();

    const BIT_STRAP1 = 1 << 0;
    const BIT_DIFG = 1 << 3;
    const BIT_GCHQ = 1 << 4;
    const BIT_HIGHNOTE = 1 << 6;
    const BIT_MI5 = 1 << 8;
    const BIT_MI6 = 1 << 9;

    await manifold.connect(strapso).registerEnclave(gchq.address, true, BIT_STRAP1 | BIT_GCHQ, 2);
    await manifold.connect(strapso).registerEnclave(difg.address, true, BIT_STRAP1 | BIT_GCHQ | BIT_DIFG, 1);
    await manifold.connect(strapso).registerEnclave(highnote.address, true, BIT_STRAP1 | BIT_HIGHNOTE, 1);
    await manifold.connect(strapso).registerEnclave(mi5.address, true, BIT_STRAP1 | BIT_MI5, 2);
    await manifold.connect(strapso).registerEnclave(mi6.address, true, BIT_STRAP1 | BIT_MI6, 2);

    // T1: Host Attestation
    await manifold.connect(gchq).attestHost(goldenPcr, nonce, nonce, 5);
    expect(await manifold.currentState()).to.equal(1);

    // T2: ALTS Replay Window
    await manifold.connect(cdsGuard).verifyAltsFrame(105, true);
    await manifold.connect(cdsGuard).verifyAltsFrame(102, true);
    await expect(manifold.connect(cdsGuard).verifyAltsFrame(102, true)).to.be.revertedWith("ALTS: duplicate replay frame");

    // T3: KAJ Sovereign Boundary
    await expect(
      manifold.connect(strapso).approveKajBoundary("THIRD_PARTY_DATA_REQUEST", true, true)
    ).to.be.revertedWith("KAJ: invalid justification code");
    await manifold.connect(strapso).approveKajBoundary("CUSTOMER_INITIATED_ACCESS", true, true);

    // T4: Telemetry Isolation (ZDR)
    await manifold.connect(difg).enforceTelemetryIsolation(false, true, false, true);

    // T5: TPI Authorization (must reject self-cosign)
    const grantDigest = ethers.keccak256(ethers.toUtf8Bytes("STRAPSO_GRANT_HIGHNOTE_01"));
    await expect(
      manifold.connect(strapso).authorizeTpiSandbox(strapso.address, grantDigest)
    ).to.be.revertedWith("IGWEL: TPI requires distinct operator");
    await manifold.connect(strapso).authorizeTpiSandbox(gchq.address, grantDigest);

    // T6: WORM Seal
    const payloadHash = ethers.sha256(ethers.toUtf8Bytes("EVENT_TPI_HIGHNOTE_EXECUTION"));
    await manifold.connect(cdsGuard).sealWormRecord(BIT_STRAP1 | BIT_GCHQ, BIT_STRAP1 | BIT_HIGHNOTE, payloadHash);
    expect(await manifold.wormCount()).to.equal(1);

    // Cross-domain network routing check (MI5 -> MI6 denied without STRAPSO CDS, allowed with cosign)
    const [deniedAllowed] = await network.connect(cdsGuard).routeCrossDomain.staticCall(mi5.address, mi6.address, false, payloadHash);
    expect(deniedAllowed).to.equal(false);
    const [cosignedAllowed] = await network.connect(cdsGuard).routeCrossDomain.staticCall(mi5.address, mi6.address, true, payloadHash);
    expect(cosignedAllowed).to.equal(true);
  });
});
