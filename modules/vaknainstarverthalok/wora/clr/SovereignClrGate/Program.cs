using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace SovereignClrGate;

public readonly record struct SecurityLabel(bool DvCleared, uint CompartmentMask, byte StrapTier);

public static class Program
{
    public static bool CheckMlsFlow(SecurityLabel s, SecurityLabel t, bool strapsoCosigned)
    {
        if (strapsoCosigned)
        {
            return true;
        }
        bool dvDom = (!s.DvCleared) || t.DvCleared;
        bool maskSub = (s.CompartmentMask & t.CompartmentMask) == s.CompartmentMask;
        bool tierDom = s.StrapTier <= t.StrapTier;
        return dvDom && maskSub && tierDom;
    }

    public static int MullerC(int a, int b, int y) => (a & b) | ((a | b) & y);

    public static string ComputeWormReceiptHex(
        ulong routeCount,
        ReadOnlySpan<byte> subject20,
        ReadOnlySpan<byte> target20,
        uint sMask,
        uint tMask,
        bool allowed,
        ReadOnlySpan<byte> payloadHash32)
    {
        // Matches Solidity: sha256(abi.encodePacked(routeCount, subject, target, sMask, tMask, allowed, payloadHash))
        // 8 + 20 + 20 + 4 + 4 + 1 + 32 = 89 bytes
        Span<byte> packed = stackalloc byte[89];
        BinaryPrimitives.WriteUInt64BigEndian(packed[..8], routeCount);
        subject20.CopyTo(packed.Slice(8, 20));
        target20.CopyTo(packed.Slice(28, 20));
        BinaryPrimitives.WriteUInt32BigEndian(packed.Slice(48, 4), sMask);
        BinaryPrimitives.WriteUInt32BigEndian(packed.Slice(52, 4), tMask);
        packed[56] = allowed ? (byte)1 : (byte)0;
        payloadHash32.CopyTo(packed.Slice(57, 32));

        byte[] digest = SHA256.HashData(packed);
        return "0x" + Convert.ToHexStringLower(digest);
    }

    public static int Main(string[] args)
    {
        // 1. Exhaustive verification over all 32,768 MLS lattice states
        int statesVerified = 0;
        foreach (bool sDv in new[] { false, true })
        {
            foreach (bool tDv in new[] { false, true })
            {
                for (uint sMask = 0; sMask < 16; sMask++)
                {
                    for (uint tMask = 0; tMask < 16; tMask++)
                    {
                        for (byte sTier = 0; sTier < 4; sTier++)
                        {
                            for (byte tTier = 0; tTier < 4; tTier++)
                            {
                                foreach (bool cosign in new[] { false, true })
                                {
                                    var sLbl = new SecurityLabel(sDv, sMask, sTier);
                                    var tLbl = new SecurityLabel(tDv, tMask, tTier);
                                    bool allowed = CheckMlsFlow(sLbl, tLbl, cosign);
                                    bool dom = ((!sDv) || tDv) && ((sMask & tMask) == sMask) && (sTier <= tTier);
                                    if (allowed && !(dom || cosign))
                                    {
                                        return 2;
                                    }
                                    statesVerified++;
                                }
                            }
                        }
                    }
                }
            }
        }

        // 2. Exhaustive Muller C-element verification
        int mullerVerified = 0;
        for (int a = 0; a <= 1; a++)
        {
            for (int b = 0; b <= 1; b++)
            {
                for (int y = 0; y <= 1; y++)
                {
                    int next = MullerC(a, b, y);
                    int expected = (a == b) ? a : y;
                    if (next != expected)
                    {
                        return 3;
                    }
                    mullerVerified++;
                }
            }
        }

        // 3. Route 0 WORM SHA-256 Receipt Parity with Solidity STRAP1EnclaveNetwork
        byte[] subject = Convert.FromHexString("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
        byte[] targetFrontier = Convert.FromHexString("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb");
        byte[] targetUntrusted = Convert.FromHexString("cccccccccccccccccccccccccccccccccccccccc");
        byte[] payloadHash = SHA256.HashData(Encoding.UTF8.GetBytes("alphafold_vasp_frontier_job_001"));

        var subLbl = new SecurityLabel(true, 0x3u, 1);
        var frontierLbl = new SecurityLabel(true, 0xFu, 2);
        var untrustedLbl = new SecurityLabel(false, 0x1u, 0);

        bool r0Allowed = CheckMlsFlow(subLbl, frontierLbl, false);
        string r0Receipt = ComputeWormReceiptHex(0UL, subject, targetFrontier, 0x3u, 0xFu, r0Allowed, payloadHash);

        bool r1Allowed = CheckMlsFlow(subLbl, untrustedLbl, false);
        string r1Receipt = ComputeWormReceiptHex(1UL, subject, targetUntrusted, 0x3u, 0x1u, r1Allowed, payloadHash);

        bool r2Allowed = CheckMlsFlow(subLbl, untrustedLbl, true);
        string r2Receipt = ComputeWormReceiptHex(2UL, subject, targetUntrusted, 0x3u, 0x1u, r2Allowed, payloadHash);

        var output = new Dictionary<string, object>
        {
            ["runtime"] = $".NET CoreCLR {Environment.Version}",
            ["cil_portable_assembly"] = typeof(Program).Assembly.GetName().Name ?? "SovereignClrGate",
            ["mls_states_verified"] = statesVerified,
            ["muller_states_verified"] = mullerVerified,
            ["route0_allowed"] = r0Allowed,
            ["route0_worm_receipt"] = r0Receipt,
            ["route1_allowed"] = r1Allowed,
            ["route1_worm_receipt"] = r1Receipt,
            ["route2_allowed"] = r2Allowed,
            ["route2_worm_receipt"] = r2Receipt,
            ["clr_verified"] = r0Allowed && (!r1Allowed) && r2Allowed && statesVerified == 32768
        };

        Console.WriteLine(JsonSerializer.Serialize(output));
        return 0;
    }
}
