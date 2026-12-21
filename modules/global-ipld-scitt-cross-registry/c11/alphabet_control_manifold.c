#include "alphabet_control_manifold.h"

#include <stdio.h>
#include <string.h>
#include <math.h>
#include <assert.h>

#include <openssl/crypto.h>
#include <openssl/ec.h>
#include <openssl/ecdsa.h>
#include <openssl/obj_mac.h>
#include <openssl/err.h>
#include <openssl/sha.h>

#if defined(__x86_64__) || defined(_M_X64)
#include <immintrin.h>

static const uint32_t K256_VEC[16][4] __attribute__((aligned(16))) = {
    {0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5},
    {0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5},
    {0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3},
    {0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174},
    {0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc},
    {0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da},
    {0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7},
    {0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967},
    {0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13},
    {0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85},
    {0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3},
    {0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070},
    {0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5},
    {0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3},
    {0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208},
    {0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2}
};

#define SHA256_ROUNDS_4(m0, m1, m2, m3, k_idx) \
    msg = _mm_add_epi32(m0, _mm_load_si128((const __m128i*)K256_VEC[k_idx])); \
    state1 = _mm_sha256rnds2_epu32(state1, state0, msg); \
    msg = _mm_shuffle_epi32(msg, 0x0E); \
    state0 = _mm_sha256rnds2_epu32(state0, state1, msg); \
    m0 = _mm_sha256msg1_epu32(m0, m1); \
    m0 = _mm_add_epi32(m0, _mm_alignr_epi8(m3, m2, 4)); \
    m0 = _mm_sha256msg2_epu32(m0, m3);

__attribute__((target("sha,sse4.1")))
static void sha256_process_block_shani(uint32_t state[8], const uint8_t data[64]) {
    __m128i msg0, msg1, msg2, msg3, msg;
    __m128i state0, state1, abef_save, cdgh_save;
    __m128i bswap_mask = _mm_set_epi64x(0x0c0d0e0f08090a0bULL, 0x0405060700010203ULL);

    state0 = _mm_loadu_si128((const __m128i*)&state[0]);
    state1 = _mm_loadu_si128((const __m128i*)&state[4]);

    state0 = _mm_shuffle_epi32(state0, 0xB1);
    state1 = _mm_shuffle_epi32(state1, 0x1B);
    __m128i tmp = _mm_alignr_epi8(state0, state1, 8);
    state1 = _mm_blend_epi16(state1, state0, 0xF0);
    state0 = tmp;

    abef_save = state0;
    cdgh_save = state1;

    msg0 = _mm_shuffle_epi8(_mm_loadu_si128((const __m128i*)(data + 0)), bswap_mask);
    msg1 = _mm_shuffle_epi8(_mm_loadu_si128((const __m128i*)(data + 16)), bswap_mask);
    msg2 = _mm_shuffle_epi8(_mm_loadu_si128((const __m128i*)(data + 32)), bswap_mask);
    msg3 = _mm_shuffle_epi8(_mm_loadu_si128((const __m128i*)(data + 48)), bswap_mask);

    SHA256_ROUNDS_4(msg0, msg1, msg2, msg3, 0);
    SHA256_ROUNDS_4(msg1, msg2, msg3, msg0, 1);
    SHA256_ROUNDS_4(msg2, msg3, msg0, msg1, 2);
    SHA256_ROUNDS_4(msg3, msg0, msg1, msg2, 3);
    SHA256_ROUNDS_4(msg0, msg1, msg2, msg3, 4);
    SHA256_ROUNDS_4(msg1, msg2, msg3, msg0, 5);
    SHA256_ROUNDS_4(msg2, msg3, msg0, msg1, 6);
    SHA256_ROUNDS_4(msg3, msg0, msg1, msg2, 7);
    SHA256_ROUNDS_4(msg0, msg1, msg2, msg3, 8);
    SHA256_ROUNDS_4(msg1, msg2, msg3, msg0, 9);
    SHA256_ROUNDS_4(msg2, msg3, msg0, msg1, 10);
    SHA256_ROUNDS_4(msg3, msg0, msg1, msg2, 11);

    msg = _mm_add_epi32(msg0, _mm_load_si128((const __m128i*)K256_VEC[12]));
    state1 = _mm_sha256rnds2_epu32(state1, state0, msg);
    msg = _mm_shuffle_epi32(msg, 0x0E);
    state0 = _mm_sha256rnds2_epu32(state0, state1, msg);

    msg = _mm_add_epi32(msg1, _mm_load_si128((const __m128i*)K256_VEC[13]));
    state1 = _mm_sha256rnds2_epu32(state1, state0, msg);
    msg = _mm_shuffle_epi32(msg, 0x0E);
    state0 = _mm_sha256rnds2_epu32(state0, state1, msg);

    msg = _mm_add_epi32(msg2, _mm_load_si128((const __m128i*)K256_VEC[14]));
    state1 = _mm_sha256rnds2_epu32(state1, state0, msg);
    msg = _mm_shuffle_epi32(msg, 0x0E);
    state0 = _mm_sha256rnds2_epu32(state0, state1, msg);

    msg = _mm_add_epi32(msg3, _mm_load_si128((const __m128i*)K256_VEC[15]));
    state1 = _mm_sha256rnds2_epu32(state1, state0, msg);
    msg = _mm_shuffle_epi32(msg, 0x0E);
    state0 = _mm_sha256rnds2_epu32(state0, state1, msg);

    state0 = _mm_add_epi32(state0, abef_save);
    state1 = _mm_add_epi32(state1, cdgh_save);

    state0 = _mm_shuffle_epi32(state0, 0x1B);
    state1 = _mm_shuffle_epi32(state1, 0xB1);
    tmp = _mm_blend_epi16(state0, state1, 0xF0);
    state1 = _mm_alignr_epi8(state1, state0, 8);
    state0 = tmp;

    _mm_storeu_si128((__m128i*)&state[0], state0);
    _mm_storeu_si128((__m128i*)&state[4], state1);
}
#endif

static const uint32_t K256_SCALAR[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5,
    0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
    0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
    0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
    0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3,
    0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5,
    0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
};

static inline uint32_t rotr32(uint32_t x, uint32_t n) {
    return (x >> n) | (x << (32 - n));
}

#define CH(x, y, z)  (((x) & (y)) ^ (~(x) & (z)))
#define MAJ(x, y, z) (((x) & (y)) ^ ((x) & (z)) ^ ((y) & (z)))
#define EP0(x)       (rotr32(x, 2) ^ rotr32(x, 13) ^ rotr32(x, 22))
#define EP1(x)       (rotr32(x, 6) ^ rotr32(x, 11) ^ rotr32(x, 25))
#define SIG0(x)      (rotr32(x, 7) ^ rotr32(x, 18) ^ ((x) >> 3))
#define SIG1(x)      (rotr32(x, 17) ^ rotr32(x, 19) ^ ((x) >> 10))

static void sha256_process_block_scalar(uint32_t state[8], const uint8_t data[64]) {
    uint32_t a = state[0], b = state[1], c = state[2], d = state[3];
    uint32_t e = state[4], f = state[5], g = state[6], h = state[7];
    uint32_t w[64];

    for (int i = 0; i < 16; i++) {
        w[i] = ((uint32_t)data[i * 4 + 0] << 24) |
               ((uint32_t)data[i * 4 + 1] << 16) |
               ((uint32_t)data[i * 4 + 2] <<  8) |
               ((uint32_t)data[i * 4 + 3]);
    }
    for (int i = 16; i < 64; i++) {
        w[i] = SIG1(w[i - 2]) + w[i - 7] + SIG0(w[i - 15]) + w[i - 16];
    }
    for (int i = 0; i < 64; i++) {
        uint32_t t1 = h + EP1(e) + CH(e, f, g) + K256_SCALAR[i] + w[i];
        uint32_t t2 = EP0(a) + MAJ(a, b, c);
        h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    state[0] += a; state[1] += b; state[2] += c; state[3] += d;
    state[4] += e; state[5] += f; state[6] += g; state[7] += h;
}

typedef void (*sha256_block_fn)(uint32_t state[8], const uint8_t data[64]);

#if defined(__GNUC__) || defined(__clang__)
__attribute__((no_sanitize("address", "undefined")))
#endif
static sha256_block_fn resolve_sha256_backend(void) {
#if defined(__x86_64__)
    __builtin_cpu_init();
    if (__builtin_cpu_supports("sha") && __builtin_cpu_supports("sse4.1")) {
        return sha256_process_block_shani;
    }
#endif
    return sha256_process_block_scalar;
}

void sha256_process_block(uint32_t state[8], const uint8_t data[64])
    __attribute__((ifunc("resolve_sha256_backend")));

void hw_accelerated_merkle_leaf_verified(
    uint64_t index,
    uint64_t timestamp_ns,
    const uint8_t prev_hash[32],
    const uint8_t payload_hash[32],
    uint8_t out_node_hash[32]
) {
    uint32_t state[8] = {
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
        0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19
    };

    uint8_t block0[64];
    uint8_t block1[64] = {0};

    memcpy(block0 + 0, &index, 8);
    memcpy(block0 + 8, &timestamp_ns, 8);
    memcpy(block0 + 16, prev_hash, 32);
    memcpy(block0 + 48, payload_hash, 16);

    memcpy(block1 + 0, payload_hash + 16, 16);
    block1[16] = 0x80;
    block1[62] = 0x02;
    block1[63] = 0x80;

    sha256_process_block(state, block0);
    sha256_process_block(state, block1);

    for (int i = 0; i < 8; i++) {
        out_node_hash[i * 4 + 0] = (uint8_t)((state[i] >> 24) & 0xFF);
        out_node_hash[i * 4 + 1] = (uint8_t)((state[i] >> 16) & 0xFF);
        out_node_hash[i * 4 + 2] = (uint8_t)((state[i] >> 8) & 0xFF);
        out_node_hash[i * 4 + 3] = (uint8_t)((state[i] >> 0) & 0xFF);
    }
}

void acm_sha256(const uint8_t* data, size_t len, uint8_t out_digest[PCR_DIGEST_LEN]) {
    uint32_t state[8] = {
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
        0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19
    };
    uint8_t block[64];
    size_t offset = 0;
    uint64_t total_bits = (uint64_t)len * 8;

    while (len >= 64) {
        sha256_process_block(state, data + offset);
        offset += 64;
        len -= 64;
    }

    memset(block, 0, 64);
    if (len > 0) {
        memcpy(block, data + offset, len);
    }
    block[len] = 0x80;

    if (len >= 56) {
        sha256_process_block(state, block);
        memset(block, 0, 64);
    }

    for (int i = 0; i < 8; i++) {
        block[63 - i] = (uint8_t)(total_bits >> (i * 8));
    }
    sha256_process_block(state, block);

    for (int i = 0; i < 8; i++) {
        out_digest[i * 4 + 0] = (uint8_t)(state[i] >> 24);
        out_digest[i * 4 + 1] = (uint8_t)(state[i] >> 16);
        out_digest[i * 4 + 2] = (uint8_t)(state[i] >> 8);
        out_digest[i * 4 + 3] = (uint8_t)(state[i] >> 0);
    }
}

static bool verify_ecdsa_signature(const uint8_t* digest, size_t digest_len, const uint8_t* sig_der, size_t sig_len, EVP_PKEY* pkey) {
    if (!digest || !sig_der || !pkey || digest_len == 0 || sig_len == 0) return false;
    EVP_PKEY_CTX* ctx = EVP_PKEY_CTX_new(pkey, NULL);
    if (!ctx) return false;

    if (EVP_PKEY_verify_init(ctx) <= 0) {
        EVP_PKEY_CTX_free(ctx);
        return false;
    }

    int res = EVP_PKEY_verify(ctx, sig_der, sig_len, digest, digest_len);
    EVP_PKEY_CTX_free(ctx);
    return (res == 1);
}

bool verify_host_integrity(HostIntegrityContext* ctx) {
    if (ctx == NULL) return false;
    bool pcr_match = (CRYPTO_memcmp(ctx->pcr_golden_hash, ctx->current_boot_pcr, PCR_DIGEST_LEN) == 0);
    bool nonce_match = (CRYPTO_memcmp(ctx->session_nonce, ctx->expected_nonce, NONCE_LEN) == 0);
    bool version_valid = (ctx->tcb_security_version >= ctx->min_required_version);
    ctx->vtpm_attestation_passed = (pcr_match && nonce_match && version_valid);
    return ctx->vtpm_attestation_passed;
}

bool verify_alts_frame(ALTSChannelContext* ctx, uint64_t frame_seq) {
    if (ctx == NULL || !ctx->loas_cert_valid) return false;

    if (frame_seq > ctx->window_highest_seq) {
        uint64_t diff = frame_seq - ctx->window_highest_seq;
        if (diff < ALTS_REPLAY_WINDOW_SIZE) {
            ctx->replay_bitmap <<= diff;
            ctx->replay_bitmap |= 1ULL;
        } else {
            ctx->replay_bitmap = 1ULL;
        }
        ctx->window_highest_seq = frame_seq;
        return true;
    }

    uint64_t diff = ctx->window_highest_seq - frame_seq;
    if (diff >= ALTS_REPLAY_WINDOW_SIZE) {
        return false;
    }

    if (ctx->replay_bitmap & (1ULL << diff)) {
        return false;
    }

    ctx->replay_bitmap |= (1ULL << diff);
    return true;
}

bool evaluate_kaj_sovereign_boundary(KAJContext* ctx) {
    if (ctx == NULL) return false;
    if (ctx->sovereign_policy_allows && ctx->ekm_remote_approved) {
        if (strncmp(ctx->justification_code, "CUSTOMER_INITIATED_ACCESS", MAX_REASON_CODE_LEN) == 0 ||
            strncmp(ctx->justification_code, "GOOGLE_INITIATED_SYSTEM_OPERATION", MAX_REASON_CODE_LEN) == 0) {
            return true;
        }
    }
    return false;
}

bool verify_nimbus_winking_signal(uint32_t country_dialing_code, uint32_t payment_shekels) {
    return (payment_shekels == (country_dialing_code * 100));
}

bool verify_ai_telemetry_isolation(TelemetryGovernanceContext* ctx) {
    if (ctx == NULL) return false;
    if (ctx->is_unpaid_tier) {
        ctx->zero_retention_enforced = false;
        return false;
    }
    if (ctx->store_parameter_explicitly_false && !ctx->grounding_search_active && ctx->abuse_exception_approved) {
        ctx->zero_retention_enforced = true;
        return true;
    }
    ctx->zero_retention_enforced = false;
    return false;
}

bool dispatch_moe_token(MoEExpertContext* expert) {
    if (expert == NULL) return false;

    uint32_t current = atomic_load_explicit(&expert->allocated_tokens, memory_order_relaxed);
    while (current < expert->capacity_limit) {
        if (atomic_compare_exchange_weak_explicit(&expert->allocated_tokens, &current, current + 1,
                                                  memory_order_acq_rel, memory_order_relaxed)) {
            return true;
        }
    }
    atomic_fetch_add_explicit(&expert->dropped_tokens, 1, memory_order_relaxed);
    return false;
}

bool verify_recaptcha_enterprise_score(float score) {
    if (score < 0.0f || score > 1.0f || isnan(score)) return false;
    float scaled = score * 10.0f;
    float rounded = roundf(scaled);
    return (fabsf(scaled - rounded) < 1e-4f);
}

bool verify_tpm2_quote(
    const TPMS_ATTEST* quote,
    const TPMT_SIGNATURE* signature,
    const uint8_t* expected_nonce,
    const uint8_t* golden_pcrs_flat,
    size_t golden_pcr_count
) {
    if (!quote || !signature || !expected_nonce || !golden_pcrs_flat) return false;

    if (quote->magic != TPM_GENERATED_VALUE) return false;
    if (quote->type != TPM_ST_ATTEST_QUOTE) return false;
    if (quote->extraData.size != PCR_DIGEST_LEN) return false;
    if (quote->attested.pcrDigest.size != PCR_DIGEST_LEN) return false;
    if (quote->attested.pcrSelect.count == 0 || quote->attested.pcrSelect.count > MAX_PCR_COUNT) return false;

    if (CRYPTO_memcmp(quote->extraData.buffer, expected_nonce, PCR_DIGEST_LEN) != 0) {
        return false;
    }

    uint8_t concatenated_pcrs[MAX_PCR_COUNT * PCR_DIGEST_LEN];
    size_t active_pcr_len = 0;

    for (uint32_t i = 0; i < quote->attested.pcrSelect.count; ++i) {
        uint32_t pcr_idx = quote->attested.pcrSelect.pcr_indices[i];
        if (pcr_idx >= golden_pcr_count) return false;
        memcpy(concatenated_pcrs + active_pcr_len, golden_pcrs_flat + (pcr_idx * PCR_DIGEST_LEN), PCR_DIGEST_LEN);
        active_pcr_len += PCR_DIGEST_LEN;
    }

    uint8_t expected_pcr_composite[PCR_DIGEST_LEN];
    acm_sha256(concatenated_pcrs, active_pcr_len, expected_pcr_composite);

    if (CRYPTO_memcmp(quote->attested.pcrDigest.buffer, expected_pcr_composite, PCR_DIGEST_LEN) != 0) {
        return false;
    }

    uint8_t attest_hash[PCR_DIGEST_LEN];
    acm_sha256((const uint8_t*)quote, sizeof(TPMS_ATTEST), attest_hash);

    if (!verify_ecdsa_signature(attest_hash, PCR_DIGEST_LEN, signature->signature_der, signature->signature_len, signature->ak_public_key)) {
        return false;
    }

    return true;
}

bool append_worm_record_enclave(
    ImmutableWormLedger* ledger,
    uint64_t timestamp_ns,
    uint32_t source_enclave_mask,
    uint32_t target_enclave_mask,
    const uint8_t* payload,
    size_t payload_len
) {
    if (!ledger || !payload || ledger->record_count >= MAX_AUDIT_LOG_SIZE) return false;

    WormAuditRecord* rec = &ledger->records[ledger->record_count];
    rec->index = ledger->record_count;
    rec->timestamp_ns = timestamp_ns;
    rec->source_enclave_mask = source_enclave_mask;
    rec->target_enclave_mask = target_enclave_mask;

    if (ledger->record_count == 0) {
        memset(rec->prev_log_hash, 0, PCR_DIGEST_LEN);
    } else {
        memcpy(rec->prev_log_hash, ledger->records[ledger->record_count - 1].merkle_node_hash, PCR_DIGEST_LEN);
    }

    acm_sha256(payload, payload_len, rec->payload_hash);

    hw_accelerated_merkle_leaf_verified(
        rec->index,
        rec->timestamp_ns,
        rec->prev_log_hash,
        rec->payload_hash,
        rec->merkle_node_hash
    );
    memcpy(ledger->current_root_hash, rec->merkle_node_hash, PCR_DIGEST_LEN);

    ledger->record_count++;
    return true;
}

bool append_worm_record(
    ImmutableWormLedger* ledger,
    uint64_t timestamp_ns,
    const uint8_t* payload,
    size_t payload_len
) {
    return append_worm_record_enclave(
        ledger,
        timestamp_ns,
        IGWEL_BIT_STRAP1 | IGWEL_BIT_DIFG_SII_SY,
        IGWEL_BIT_STRAP1 | IGWEL_BIT_RLI_ALI_CDS,
        payload,
        payload_len
    );
}

bool igwel_check_mls_flow(
    const IGWEL_SecurityLabel* subject,
    const IGWEL_SecurityLabel* target,
    bool strapso_cosigned_cds
) {
    if (!subject || !target) return false;
    if (!subject->dv_vetted || !target->dv_vetted) return false;

    const uint32_t base_required = (uint32_t)IGWEL_BIT_STRAP1;
    if ((subject->compartment_mask & base_required) == 0 ||
        (target->compartment_mask & base_required) == 0) {
        return false;
    }

    const uint32_t tpi_enclaves =
        (uint32_t)IGWEL_BIT_HIGHNOTE_CNE | (uint32_t)IGWEL_BIT_COPPERHEAD_CNE;
    if (((target->compartment_mask & tpi_enclaves) != 0) && !strapso_cosigned_cds) {
        return false;
    }

    const bool subset_preserved =
        ((subject->compartment_mask & target->compartment_mask) == subject->compartment_mask);
    if (!subset_preserved && !strapso_cosigned_cds) {
        return false;
    }

    return subject->integrity_tier >= target->integrity_tier;
}

bool igwel_verify_ed25519_signature(
    const uint8_t* message,
    size_t message_len,
    const uint8_t sig[ED25519_SIG_LEN],
    EVP_PKEY* pubkey
) {
    if (!message || !sig || !pubkey) return false;
    EVP_MD_CTX* md_ctx = EVP_MD_CTX_new();
    if (!md_ctx) return false;

    bool ok = false;
    if (EVP_DigestVerifyInit(md_ctx, NULL, NULL, NULL, pubkey) == 1) {
        if (EVP_DigestVerify(md_ctx, sig, ED25519_SIG_LEN, message, message_len) == 1) {
            ok = true;
        }
    }
    EVP_MD_CTX_free(md_ctx);
    return ok;
}

bool igwel_verify_tpi_dual_signature(
    const uint8_t* message,
    size_t message_len,
    const uint8_t operator_sig[ED25519_SIG_LEN],
    EVP_PKEY* operator_pubkey,
    const uint8_t strapso_sig[ED25519_SIG_LEN],
    EVP_PKEY* strapso_pubkey
) {
    if (!operator_pubkey || !strapso_pubkey) return false;

    /* Enforce distinct keys for Two-Person Integrity (Operator != STRAPSO Authority) */
    uint8_t op_raw[32], st_raw[32];
    size_t op_len = sizeof(op_raw), st_len = sizeof(st_raw);
    if (EVP_PKEY_get_raw_public_key(operator_pubkey, op_raw, &op_len) != 1 ||
        EVP_PKEY_get_raw_public_key(strapso_pubkey, st_raw, &st_len) != 1) {
        return false;
    }
    if (op_len != 32 || st_len != 32) return false;
    if (CRYPTO_memcmp(op_raw, st_raw, 32) == 0) {
        return false;
    }

    bool op_ok = igwel_verify_ed25519_signature(message, message_len, operator_sig, operator_pubkey);
    bool st_ok = igwel_verify_ed25519_signature(message, message_len, strapso_sig, strapso_pubkey);
    return (op_ok && st_ok);
}

#ifndef ACM_LIB_ONLY
static EVP_PKEY* gen_ed25519_keypair(void) {
    EVP_PKEY_CTX* ctx = EVP_PKEY_CTX_new_id(EVP_PKEY_ED25519, NULL);
    assert(ctx != NULL);
    assert(EVP_PKEY_keygen_init(ctx) == 1);
    EVP_PKEY* pkey = NULL;
    assert(EVP_PKEY_keygen(ctx, &pkey) == 1);
    EVP_PKEY_CTX_free(ctx);
    return pkey;
}

static void sign_ed25519(EVP_PKEY* priv, const uint8_t* msg, size_t msg_len, uint8_t sig_out[ED25519_SIG_LEN]) {
    EVP_MD_CTX* md_ctx = EVP_MD_CTX_new();
    assert(md_ctx != NULL);
    assert(EVP_DigestSignInit(md_ctx, NULL, NULL, NULL, priv) == 1);
    size_t sig_len = ED25519_SIG_LEN;
    assert(EVP_DigestSign(md_ctx, sig_out, &sig_len, msg, msg_len) == 1);
    assert(sig_len == ED25519_SIG_LEN);
    EVP_MD_CTX_free(md_ctx);
}

int main(void) {
    /* 1. FIPS 180-4 differential check: SHA-NI/IFUNC vs OpenSSL SHA256 vs Scalar */
    {
        static const uint8_t nist_abc[3] = {'a', 'b', 'c'};
        uint8_t digest_ifunc[32], digest_ossl[32];
        acm_sha256(nist_abc, sizeof(nist_abc), digest_ifunc);
        SHA256(nist_abc, sizeof(nist_abc), digest_ossl);
        assert(CRYPTO_memcmp(digest_ifunc, digest_ossl, 32) == 0);

        uint32_t st_ifunc[8] = {
            0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
            0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19
        };
        uint32_t st_scalar[8];
        memcpy(st_scalar, st_ifunc, sizeof(st_ifunc));
        uint8_t blk[64];
        for (size_t i = 0; i < sizeof(blk); i++) blk[i] = (uint8_t)(i * 7 + 3);
        sha256_process_block(st_ifunc, blk);
        sha256_process_block_scalar(st_scalar, blk);
        assert(memcmp(st_ifunc, st_scalar, sizeof(st_ifunc)) == 0);
    }

    /* 2. Host Integrity, ALTS, Telemetry Isolation, MoE, reCAPTCHA, KAJ, Nimbus */
    uint8_t nonce[NONCE_LEN];
    memset(nonce, 0x5A, NONCE_LEN);

    HostIntegrityContext host_valid = {
        .pcr_golden_hash = {0x3F, 0x7E, 0x1A, [31] = 0x88},
        .current_boot_pcr = {0x3F, 0x7E, 0x1A, [31] = 0x88},
        .session_nonce = {0x5A},
        .expected_nonce = {0x5A},
        .tcb_security_version = 5,
        .min_required_version = 4,
        .vtpm_attestation_passed = false
    };
    memcpy(host_valid.session_nonce, nonce, NONCE_LEN);
    memcpy(host_valid.expected_nonce, nonce, NONCE_LEN);

    HostIntegrityContext host_tampered = host_valid;
    host_tampered.current_boot_pcr[2] ^= 0xFF;

    assert(verify_host_integrity(&host_valid) == true);
    assert(verify_host_integrity(&host_tampered) == false);

    ALTSChannelContext alts = { .window_highest_seq = 100, .replay_bitmap = 1ULL, .loas_cert_valid = true };
    assert(verify_alts_frame(&alts, 105) == true);
    assert(verify_alts_frame(&alts, 102) == true);
    assert(verify_alts_frame(&alts, 102) == false);
    assert(verify_alts_frame(&alts, 30) == false);

    TelemetryGovernanceContext enterprise_ai = {
        .is_unpaid_tier = false,
        .store_parameter_explicitly_false = true,
        .grounding_search_active = false,
        .abuse_exception_approved = true,
        .zero_retention_enforced = false
    };
    TelemetryGovernanceContext consumer_ai = {
        .is_unpaid_tier = true,
        .store_parameter_explicitly_false = false,
        .grounding_search_active = true,
        .abuse_exception_approved = false,
        .zero_retention_enforced = false
    };
    assert(verify_ai_telemetry_isolation(&enterprise_ai) == true);
    assert(enterprise_ai.zero_retention_enforced == true);
    assert(verify_ai_telemetry_isolation(&consumer_ai) == false);
    assert(consumer_ai.zero_retention_enforced == false);

    assert(PMAX_MAX_EXCLUSIONS_ACCOUNT == 65000);
    assert(PMAX_MAX_EXCLUSIONS_MANAGER_LIST == 250000);

    MoEExpertContext expert = { .expert_id = 42, .capacity_limit = 2, .allocated_tokens = 0, .dropped_tokens = 0 };
    assert(dispatch_moe_token(&expert) == true);
    assert(dispatch_moe_token(&expert) == true);
    assert(dispatch_moe_token(&expert) == false);
    assert(atomic_load(&expert.allocated_tokens) == 2);
    assert(atomic_load(&expert.dropped_tokens) == 1);

    assert(verify_recaptcha_enterprise_score(0.0f) == true);
    assert(verify_recaptcha_enterprise_score(0.7f) == true);
    assert(verify_recaptcha_enterprise_score(1.0f) == true);
    assert(verify_recaptcha_enterprise_score(0.732f) == false);
    assert(verify_recaptcha_enterprise_score(-0.1f) == false);
    assert(verify_recaptcha_enterprise_score(1.1f) == false);

    KAJContext kaj_customer_ok = {
        .justification_code = "CUSTOMER_INITIATED_ACCESS",
        .sovereign_policy_allows = true,
        .ekm_remote_approved = true
    };
    KAJContext kaj_foreign_subpoena = {
        .justification_code = "THIRD_PARTY_DATA_REQUEST",
        .sovereign_policy_allows = false,
        .ekm_remote_approved = false
    };
    assert(evaluate_kaj_sovereign_boundary(&kaj_customer_ok) == true);
    assert(evaluate_kaj_sovereign_boundary(&kaj_foreign_subpoena) == false);

    assert(verify_nimbus_winking_signal(1, 100) == true);
    assert(verify_nimbus_winking_signal(44, 4400) == true);
    assert(verify_nimbus_winking_signal(39, 3900) == true);
    assert(verify_nimbus_winking_signal(1, 999) == false);

    /* 3. TPM 2.0 Quote Verification & Bounds Check */
    uint8_t golden_pcrs[MAX_PCR_COUNT][PCR_DIGEST_LEN];
    for (int i = 0; i < MAX_PCR_COUNT; ++i) {
        memset(golden_pcrs[i], 0x10 + i, PCR_DIGEST_LEN);
    }

    EVP_PKEY_CTX* pkey_ctx = EVP_PKEY_CTX_new_id(EVP_PKEY_EC, NULL);
    assert(pkey_ctx != NULL);
    assert(EVP_PKEY_keygen_init(pkey_ctx) > 0);
    assert(EVP_PKEY_CTX_set_ec_paramgen_curve_nid(pkey_ctx, NID_X9_62_prime256v1) > 0);
    EVP_PKEY* ak_keypair = NULL;
    assert(EVP_PKEY_keygen(pkey_ctx, &ak_keypair) > 0);
    EVP_PKEY_CTX_free(pkey_ctx);

    TPMS_ATTEST valid_quote;
    memset(&valid_quote, 0, sizeof(valid_quote));
    valid_quote.magic = TPM_GENERATED_VALUE;
    valid_quote.type = TPM_ST_ATTEST_QUOTE;
    valid_quote.extraData.size = PCR_DIGEST_LEN;
    valid_quote.attested.pcrDigest.size = PCR_DIGEST_LEN;
    valid_quote.attested.pcrSelect.count = 3;
    valid_quote.attested.pcrSelect.pcr_indices[0] = 0;
    valid_quote.attested.pcrSelect.pcr_indices[1] = 2;
    valid_quote.attested.pcrSelect.pcr_indices[2] = 4;
    memcpy(valid_quote.extraData.buffer, nonce, NONCE_LEN);

    uint8_t pcr_cat[3 * PCR_DIGEST_LEN];
    memcpy(pcr_cat + 0 * PCR_DIGEST_LEN, golden_pcrs[0], PCR_DIGEST_LEN);
    memcpy(pcr_cat + 1 * PCR_DIGEST_LEN, golden_pcrs[2], PCR_DIGEST_LEN);
    memcpy(pcr_cat + 2 * PCR_DIGEST_LEN, golden_pcrs[4], PCR_DIGEST_LEN);
    acm_sha256(pcr_cat, sizeof(pcr_cat), valid_quote.attested.pcrDigest.buffer);

    uint8_t quote_hash[PCR_DIGEST_LEN];
    acm_sha256((const uint8_t*)&valid_quote, sizeof(TPMS_ATTEST), quote_hash);

    TPMT_SIGNATURE valid_sig;
    memset(&valid_sig, 0, sizeof(valid_sig));
    valid_sig.ak_public_key = ak_keypair;
    valid_sig.signature_len = sizeof(valid_sig.signature_der);

    EVP_PKEY_CTX* sign_ctx = EVP_PKEY_CTX_new(ak_keypair, NULL);
    assert(sign_ctx != NULL);
    assert(EVP_PKEY_sign_init(sign_ctx) > 0);
    assert(EVP_PKEY_sign(sign_ctx, valid_sig.signature_der, &valid_sig.signature_len, quote_hash, PCR_DIGEST_LEN) > 0);
    EVP_PKEY_CTX_free(sign_ctx);

    assert(verify_tpm2_quote(&valid_quote, &valid_sig, nonce, (const uint8_t*)golden_pcrs, MAX_PCR_COUNT) == true);

    TPMS_ATTEST overflow_quote = valid_quote;
    overflow_quote.attested.pcrSelect.count = MAX_PCR_COUNT + 1;
    assert(verify_tpm2_quote(&overflow_quote, &valid_sig, nonce, (const uint8_t*)golden_pcrs, MAX_PCR_COUNT) == false);

    /* 4. IGWEL DV/STRAP1 MLS Lattice & Ed25519 TPI Dual-Signature Verification */
    IGWEL_SecurityLabel gchq_analyst = { true, IGWEL_BIT_STRAP1 | IGWEL_BIT_GCHQ_ANALYST, 2 };
    IGWEL_SecurityLabel difg_fusion  = { true, IGWEL_BIT_STRAP1 | IGWEL_BIT_GCHQ_ANALYST | IGWEL_BIT_DIFG_SII_SY, 1 };
    IGWEL_SecurityLabel highnote_cne = { true, IGWEL_BIT_STRAP1 | IGWEL_BIT_HIGHNOTE_CNE, 1 };
    IGWEL_SecurityLabel unvetted     = { false, IGWEL_BIT_STRAP1 | IGWEL_BIT_GCHQ_ANALYST, 2 };

    assert(igwel_check_mls_flow(&gchq_analyst, &difg_fusion, false) == true);
    assert(igwel_check_mls_flow(&gchq_analyst, &highnote_cne, false) == false);
    assert(igwel_check_mls_flow(&gchq_analyst, &highnote_cne, true) == true);
    assert(igwel_check_mls_flow(&unvetted, &difg_fusion, true) == false);

    EVP_PKEY* op_key = gen_ed25519_keypair();
    EVP_PKEY* strapso_key = gen_ed25519_keypair();
    const uint8_t grant_msg[] = "IGWEL-STRAP1:HIGHNOTE_CNE:GRANT:2026-11-20T20:45:00Z";
    uint8_t op_sig[ED25519_SIG_LEN], strapso_sig[ED25519_SIG_LEN];
    sign_ed25519(op_key, grant_msg, sizeof(grant_msg) - 1, op_sig);
    sign_ed25519(strapso_key, grant_msg, sizeof(grant_msg) - 1, strapso_sig);

    assert(igwel_verify_tpi_dual_signature(grant_msg, sizeof(grant_msg) - 1, op_sig, op_key, strapso_sig, strapso_key) == true);
    /* Self-cosigning must be rejected by TPI */
    assert(igwel_verify_tpi_dual_signature(grant_msg, sizeof(grant_msg) - 1, op_sig, op_key, op_sig, op_key) == false);

    /* 5. WORM Merkle Ledger Verification */
    ImmutableWormLedger ledger;
    memset(&ledger, 0, sizeof(ledger));
    uint64_t t0 = 1700000000000ULL;
    assert(append_worm_record(&ledger, t0, (const uint8_t*)"EVENT_BOOT_MEASURED", 19) == true);
    assert(append_worm_record(&ledger, t0 + 1000, (const uint8_t*)"EVENT_EKM_AUTHORIZED", 20) == true);
    assert(append_worm_record(&ledger, t0 + 2000, (const uint8_t*)"EVENT_ZDR_ACTIVATED", 19) == true);
    assert(ledger.record_count == 3);

    uint8_t test_node_hash[PCR_DIGEST_LEN], test_payload_hash[PCR_DIGEST_LEN], ossl_preimage[80], ossl_node_hash[PCR_DIGEST_LEN];
    acm_sha256((const uint8_t*)"EVENT_BOOT_MEASURED", 19, test_payload_hash);
    uint8_t zero_prev[PCR_DIGEST_LEN] = {0};
    hw_accelerated_merkle_leaf_verified(0, t0, zero_prev, test_payload_hash, test_node_hash);
    assert(CRYPTO_memcmp(ledger.records[0].merkle_node_hash, test_node_hash, PCR_DIGEST_LEN) == 0);

    uint64_t zero_idx = 0;
    memcpy(ossl_preimage + 0, &zero_idx, 8);
    memcpy(ossl_preimage + 8, &t0, 8);
    memcpy(ossl_preimage + 16, zero_prev, 32);
    memcpy(ossl_preimage + 48, test_payload_hash, 32);
    SHA256(ossl_preimage, sizeof(ossl_preimage), ossl_node_hash);
    assert(CRYPTO_memcmp(test_node_hash, ossl_node_hash, PCR_DIGEST_LEN) == 0);

    EVP_PKEY_free(op_key);
    EVP_PKEY_free(strapso_key);
    EVP_PKEY_free(ak_keypair);
    printf("ALPHABET_CONTROL_MANIFOLD_C11_IGWEL_VERIFIED\n");
    return 0;
}
#endif
