#ifndef CAUSAL_RECONCILER_HPP
#define CAUSAL_RECONCILER_HPP

#include <array>
#include <vector>
#include <string>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <algorithm>
#include <openssl/evp.h>

struct OrthogonalSensorStream {
    std::string modality_id;     // e.g. "SWIR_TANAGER_HYPERSPECTRAL_CH4", "SWIR_SENTINEL5P_TROPOMI_CH4", "GRID_EIA930_HOURLY_BALANCE", "SAR_SENTINEL1_C_BAND"
    double declared_value;
    double physical_observed;
    double sigma_uncertainty;
    bool witness_quorum_verified;
};

struct ReconciliationVerdict {
    std::array<uint8_t, 32> statement_cid;
    double mahalanobis_residual;
    size_t corroborated_modalities;
    bool anomaly_confirmed;
    uint32_t operator_uid;
};

class CrossRegistryCausalReconciler {
private:
    double critical_threshold_;
    size_t min_witness_quorum_;

public:
    CrossRegistryCausalReconciler(double critical_threshold = 3.0, size_t min_quorum = 2)
        : critical_threshold_(critical_threshold), min_witness_quorum_(min_quorum) {}

    static std::array<uint8_t, 32> compute_ipld_cid_digest(const void* data, size_t len) {
        std::array<uint8_t, 32> digest{};
        EVP_MD_CTX* ctx = EVP_MD_CTX_new();
        if (!ctx) return digest;

        unsigned int out_len = 0;
        EVP_DigestInit_ex(ctx, EVP_sha256(), nullptr);
        EVP_DigestUpdate(ctx, "ipld-dag-cbor-v1:", 17);
        EVP_DigestUpdate(ctx, data, len);
        EVP_DigestFinal_ex(ctx, digest.data(), &out_len);
        EVP_MD_CTX_free(ctx);
        return digest;
    }

    static std::string cid_to_hex(const std::array<uint8_t, 32>& cid) {
        char buf[65];
        for (size_t i = 0; i < 32; ++i) {
            std::snprintf(buf + i * 2, 3, "%02x", cid[i]);
        }
        buf[64] = '\0';
        return std::string("bafkrei") + std::string(buf);
    }

    ReconciliationVerdict evaluate_and_bind(
        uint32_t operator_uid,
        const std::vector<OrthogonalSensorStream>& streams,
        std::vector<double>& physical_supply_vector
    ) const {
        ReconciliationVerdict verdict{};
        verdict.operator_uid = operator_uid;
        verdict.corroborated_modalities = 0;

        double chi_sq_sum = 0.0;
        std::string canonical_statement = "SCITT-RFC9943|uid=" + std::to_string(operator_uid);

        for (size_t i = 0; i < streams.size(); ++i) {
            const auto& s = streams[i];
            if (!s.witness_quorum_verified || s.sigma_uncertainty <= 1e-12) continue;

            double diff = s.physical_observed - s.declared_value;
            double z = diff / s.sigma_uncertainty;
            chi_sq_sum += z * z;
            verdict.corroborated_modalities++;

            canonical_statement += "|" + s.modality_id +
                ":decl=" + std::to_string(s.declared_value) +
                ":phys=" + std::to_string(s.physical_observed);

            if (i < physical_supply_vector.size()) {
                physical_supply_vector[i] = std::max(0.0, s.physical_observed);
            }
        }

        verdict.mahalanobis_residual = std::sqrt(chi_sq_sum);
        verdict.statement_cid = compute_ipld_cid_digest(
            canonical_statement.data(), canonical_statement.size()
        );
        verdict.anomaly_confirmed =
            (verdict.corroborated_modalities >= min_witness_quorum_) &&
            (verdict.mahalanobis_residual > critical_threshold_);

        return verdict;
    }
};

#endif // CAUSAL_RECONCILER_HPP
