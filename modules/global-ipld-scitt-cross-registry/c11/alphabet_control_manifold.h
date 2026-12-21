#ifndef ALPHABET_CONTROL_MANIFOLD_H
#define ALPHABET_CONTROL_MANIFOLD_H

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <openssl/evp.h>

#ifdef __cplusplus
#include <atomic>
#define ACM_ATOMIC_U32 std::atomic<uint32_t>
extern "C" {
#else
#include <stdatomic.h>
#define ACM_ATOMIC_U32 _Atomic uint32_t
#endif

#define PCR_DIGEST_LEN 32
#define NONCE_LEN 32
#define MAX_REASON_CODE_LEN 64
#define PMAX_MAX_EXCLUSIONS_ACCOUNT 65000
#define PMAX_MAX_EXCLUSIONS_MANAGER_LIST 250000
#define ALTS_REPLAY_WINDOW_SIZE 64
#define TPM_GENERATED_VALUE 0xFF544347u
#define TPM_ST_ATTEST_QUOTE 0x8018u
#define MAX_PCR_COUNT 24
#define MAX_AUDIT_LOG_SIZE 1024
#define ED25519_SIG_LEN 64

typedef enum {
    IGWEL_BIT_STRAP1         = (1u << 0),
    IGWEL_BIT_STRAPSO_AUTH   = (1u << 1),
    IGWEL_BIT_RLI_ALI_CDS    = (1u << 2),
    IGWEL_BIT_DIFG_SII_SY    = (1u << 3),
    IGWEL_BIT_GCHQ_ANALYST   = (1u << 4),
    IGWEL_BIT_JTRIG_DESKTOP  = (1u << 5),
    IGWEL_BIT_HIGHNOTE_CNE   = (1u << 6),
    IGWEL_BIT_COPPERHEAD_CNE = (1u << 7),
    IGWEL_BIT_MI5_NEXUS_BSS  = (1u << 8),
    IGWEL_BIT_MI6_CADDIS_SIS = (1u << 9)
} IGWEL_EnclaveBit;

typedef struct {
    bool     dv_vetted;
    uint32_t compartment_mask;
    uint8_t  integrity_tier; /* 0 = untrusted, 1 = standard enclave, 2 = CDS guard, 3 = STRAPSO root */
} IGWEL_SecurityLabel;

typedef struct {
    uint8_t  pcr_golden_hash[PCR_DIGEST_LEN];
    uint8_t  current_boot_pcr[PCR_DIGEST_LEN];
    uint8_t  session_nonce[NONCE_LEN];
    uint8_t  expected_nonce[NONCE_LEN];
    uint32_t tcb_security_version;
    uint32_t min_required_version;
    bool     vtpm_attestation_passed;
} HostIntegrityContext;

typedef struct {
    char     justification_code[MAX_REASON_CODE_LEN];
    bool     sovereign_policy_allows;
    bool     ekm_remote_approved;
} KAJContext;

typedef struct {
    uint64_t window_highest_seq;
    uint64_t replay_bitmap;
    bool     loas_cert_valid;
} ALTSChannelContext;

typedef struct {
    bool     is_unpaid_tier;
    bool     store_parameter_explicitly_false;
    bool     grounding_search_active;
    bool     abuse_exception_approved;
    bool     zero_retention_enforced;
} TelemetryGovernanceContext;

typedef struct {
    uint32_t       expert_id;
    uint32_t       capacity_limit;
    ACM_ATOMIC_U32 allocated_tokens;
    ACM_ATOMIC_U32 dropped_tokens;
} MoEExpertContext;

typedef struct {
    uint16_t size;
    uint8_t  buffer[PCR_DIGEST_LEN];
} TPM2B_DIGEST;

typedef struct {
    uint32_t count;
    uint32_t pcr_indices[MAX_PCR_COUNT];
} TPML_PCR_SELECTION;

typedef struct {
    TPML_PCR_SELECTION pcrSelect;
    TPM2B_DIGEST       pcrDigest;
} TPMS_QUOTE_INFO;

typedef struct {
    uint32_t        magic;
    uint16_t        type;
    TPM2B_DIGEST    qualifiedSigner;
    TPM2B_DIGEST    extraData;
    TPMS_QUOTE_INFO attested;
} TPMS_ATTEST;

typedef struct {
    uint8_t   signature_der[128];
    size_t    signature_len;
    EVP_PKEY* ak_public_key;
} TPMT_SIGNATURE;

typedef struct {
    uint64_t index;
    uint64_t timestamp_ns;
    uint32_t source_enclave_mask;
    uint32_t target_enclave_mask;
    uint8_t  prev_log_hash[PCR_DIGEST_LEN];
    uint8_t  payload_hash[PCR_DIGEST_LEN];
    uint8_t  merkle_node_hash[PCR_DIGEST_LEN];
} WormAuditRecord;

typedef struct {
    WormAuditRecord records[MAX_AUDIT_LOG_SIZE];
    uint32_t        record_count;
    uint8_t         current_root_hash[PCR_DIGEST_LEN];
} ImmutableWormLedger;

void sha256_process_block(uint32_t state[8], const uint8_t data[64]);
void acm_sha256(const uint8_t* data, size_t len, uint8_t out_digest[PCR_DIGEST_LEN]);

void hw_accelerated_merkle_leaf_verified(
    uint64_t index,
    uint64_t timestamp_ns,
    const uint8_t prev_hash[32],
    const uint8_t payload_hash[32],
    uint8_t out_node_hash[32]
);

bool verify_host_integrity(HostIntegrityContext* ctx);
bool verify_alts_frame(ALTSChannelContext* ctx, uint64_t frame_seq);
bool evaluate_kaj_sovereign_boundary(KAJContext* ctx);
bool verify_nimbus_winking_signal(uint32_t country_dialing_code, uint32_t payment_shekels);
bool verify_ai_telemetry_isolation(TelemetryGovernanceContext* ctx);
bool dispatch_moe_token(MoEExpertContext* expert);
bool verify_recaptcha_enterprise_score(float score);

bool verify_tpm2_quote(
    const TPMS_ATTEST* quote,
    const TPMT_SIGNATURE* signature,
    const uint8_t* expected_nonce,
    const uint8_t* golden_pcrs_flat,
    size_t golden_pcr_count
);

bool append_worm_record(
    ImmutableWormLedger* ledger,
    uint64_t timestamp_ns,
    const uint8_t* payload,
    size_t payload_len
);

bool append_worm_record_enclave(
    ImmutableWormLedger* ledger,
    uint64_t timestamp_ns,
    uint32_t source_enclave_mask,
    uint32_t target_enclave_mask,
    const uint8_t* payload,
    size_t payload_len
);

bool igwel_check_mls_flow(
    const IGWEL_SecurityLabel* subject,
    const IGWEL_SecurityLabel* target,
    bool strapso_cosigned_cds
);

bool igwel_verify_ed25519_signature(
    const uint8_t* message,
    size_t message_len,
    const uint8_t sig[ED25519_SIG_LEN],
    EVP_PKEY* pubkey
);

bool igwel_verify_tpi_dual_signature(
    const uint8_t* message,
    size_t message_len,
    const uint8_t operator_sig[ED25519_SIG_LEN],
    EVP_PKEY* operator_pubkey,
    const uint8_t strapso_sig[ED25519_SIG_LEN],
    EVP_PKEY* strapso_pubkey
);

#ifdef __cplusplus
}
#endif

#endif /* ALPHABET_CONTROL_MANIFOLD_H */
