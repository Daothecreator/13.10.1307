#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace titan::edge {

enum class Modality : uint8_t { EO = 0, IR = 1, SAR = 2, MTI = 3 };

inline const char* modality_name(Modality m) {
    switch (m) {
        case Modality::EO:  return "EO";
        case Modality::IR:  return "IR";
        case Modality::SAR: return "SAR";
        case Modality::MTI: return "MTI";
    }
    throw std::invalid_argument("Unknown modality");
}

struct SensorObservation {
    Modality modality;
    std::string sensor_id;
    uint64_t lamport_ts;
    double lat_deg;
    double lon_deg;
    double alt_m;
    double var_lat;
    double var_lon;
    double var_alt;
    double cv_confidence;
    std::string target_class;
};

struct FusedTrack {
    std::string track_id;
    uint64_t lamport_ts;
    double lat_deg;
    double lon_deg;
    double alt_m;
    double var_lat;
    double var_lon;
    double var_alt;
    double interval_radius_m;
    double fused_confidence;
    double shannon_modality_entropy_bits;
    std::vector<std::string> modalities;
    std::string dominant_class;
    std::string deterministic_digest_hex;
};

// Deterministic 64-bit FNV-1a over canonical serialized track fields
inline uint64_t fnv1a_64(const std::string& data) {
    uint64_t hash = 14695981039346656037ULL;
    for (unsigned char c : data) {
        hash ^= static_cast<uint64_t>(c);
        hash *= 1099511628211ULL;
    }
    return hash;
}

inline std::string to_hex64(uint64_t value) {
    std::ostringstream oss;
    oss << std::hex << std::setw(16) << std::setfill('0') << value;
    return oss.str();
}

// Conservative Covariance Intersection (CI) fusion across independent or
// unknown-correlation EO/IR/SAR/MTI observations.
// Given diagonal covariances P_i = diag(var_lat, var_lon, var_alt),
// weights w_i = (1 / trace(P_i)) / sum_j(1 / trace(P_j)), sum(w_i) = 1.
// P_fused^{-1} = sum_i w_i * P_i^{-1}, x_fused = P_fused * sum_i w_i * P_i^{-1} * x_i.
FusedTrack fuse_covariance_intersection(
    const std::string& track_id,
    const std::vector<SensorObservation>& observations
) {
    if (observations.empty()) {
        throw std::invalid_argument("Cannot fuse empty observation set");
    }

    double sum_inv_trace = 0.0;
    std::vector<double> inv_traces;
    inv_traces.reserve(observations.size());
    uint64_t max_lamport = 0;

    for (const auto& obs : observations) {
        if (obs.var_lat <= 0.0 || obs.var_lon <= 0.0 || obs.var_alt <= 0.0) {
            throw std::invalid_argument("Variances must be strictly positive");
        }
        if (obs.cv_confidence < 0.0 || obs.cv_confidence > 1.0) {
            throw std::invalid_argument("CV confidence must lie in [0, 1]");
        }
        double tr = obs.var_lat + obs.var_lon + obs.var_alt;
        double inv_tr = 1.0 / tr;
        inv_traces.push_back(inv_tr);
        sum_inv_trace += inv_tr;
        if (obs.lamport_ts > max_lamport) {
            max_lamport = obs.lamport_ts;
        }
    }

    double info_lat = 0.0, info_lon = 0.0, info_alt = 0.0;
    double wsum_lat = 0.0, wsum_lon = 0.0, wsum_alt = 0.0;
    double log_complement = 0.0;
    std::array<uint32_t, 4> modality_counts = {0, 0, 0, 0};
    std::vector<std::string> unique_modalities;

    for (size_t i = 0; i < observations.size(); ++i) {
        const auto& obs = observations[i];
        double w = inv_traces[i] / sum_inv_trace;

        double i_lat = w / obs.var_lat;
        double i_lon = w / obs.var_lon;
        double i_alt = w / obs.var_alt;

        info_lat += i_lat;
        info_lon += i_lon;
        info_alt += i_alt;

        wsum_lat += i_lat * obs.lat_deg;
        wsum_lon += i_lon * obs.lon_deg;
        wsum_alt += i_alt * obs.alt_m;

        // Noisy-OR multi-modal corroboration confidence capped strictly below 1.0
        double clamped_c = std::min(obs.cv_confidence, 0.999999);
        log_complement += std::log(1.0 - clamped_c);

        uint8_t idx = static_cast<uint8_t>(obs.modality);
        if (modality_counts[idx] == 0) {
            unique_modalities.emplace_back(modality_name(obs.modality));
        }
        modality_counts[idx]++;
    }

    std::sort(unique_modalities.begin(), unique_modalities.end());

    double var_lat = 1.0 / info_lat;
    double var_lon = 1.0 / info_lon;
    double var_alt = 1.0 / info_alt;

    double lat = wsum_lat * var_lat;
    double lon = wsum_lon * var_lon;
    double alt = wsum_alt * var_alt;

    // Conservative 3-sigma horizontal + vertical interval bound in meters
    constexpr double METERS_PER_DEG_LAT = 111320.0;
    double meters_per_deg_lon = METERS_PER_DEG_LAT * std::cos(lat * M_PI / 180.0);
    double sigma_lat_m = std::sqrt(var_lat) * METERS_PER_DEG_LAT;
    double sigma_lon_m = std::sqrt(var_lon) * std::abs(meters_per_deg_lon);
    double sigma_alt_m = std::sqrt(var_alt);
    double interval_radius_m = 3.0 * std::sqrt(
        sigma_lat_m * sigma_lat_m +
        sigma_lon_m * sigma_lon_m +
        sigma_alt_m * sigma_alt_m
    );

    double fused_conf = 1.0 - std::exp(log_complement);

    // Shannon entropy across observed modalities
    double entropy = 0.0;
    double n_obs = static_cast<double>(observations.size());
    for (uint32_t cnt : modality_counts) {
        if (cnt > 0) {
            double p = static_cast<double>(cnt) / n_obs;
            entropy -= p * std::log2(p);
        }
    }

    // Dominant class by highest confidence observation
    const auto best_it = std::max_element(
        observations.begin(),
        observations.end(),
        [](const SensorObservation& a, const SensorObservation& b) {
            return a.cv_confidence < b.cv_confidence;
        }
    );

    FusedTrack track{
        track_id,
        max_lamport + 1,
        lat,
        lon,
        alt,
        var_lat,
        var_lon,
        var_alt,
        interval_radius_m,
        fused_conf,
        entropy,
        unique_modalities,
        best_it->target_class,
        ""
    };

    std::ostringstream canonical;
    canonical << std::fixed << std::setprecision(9)
              << track.track_id << "|" << track.lamport_ts << "|"
              << track.lat_deg << "|" << track.lon_deg << "|" << track.alt_m << "|"
              << track.var_lat << "|" << track.var_lon << "|" << track.var_alt << "|"
              << track.fused_confidence << "|" << track.dominant_class;
    track.deterministic_digest_hex = to_hex64(fnv1a_64(canonical.str()));
    return track;
}

void emit_track_json(const FusedTrack& t, std::ostream& os) {
    os << std::fixed << std::setprecision(9);
    os << "{"
       << "\"alt_m\":" << t.alt_m << ","
       << "\"deterministic_digest_hex\":\"" << t.deterministic_digest_hex << "\","
       << "\"dominant_class\":\"" << t.dominant_class << "\","
       << "\"fused_confidence\":" << t.fused_confidence << ","
       << "\"interval_radius_m\":" << t.interval_radius_m << ","
       << "\"lamport_ts\":" << t.lamport_ts << ","
       << "\"lat_deg\":" << t.lat_deg << ","
       << "\"lon_deg\":" << t.lon_deg << ","
       << "\"modalities\":[";
    for (size_t i = 0; i < t.modalities.size(); ++i) {
        if (i > 0) os << ",";
        os << "\"" << t.modalities[i] << "\"";
    }
    os << "],"
       << "\"shannon_modality_entropy_bits\":" << t.shannon_modality_entropy_bits << ","
       << "\"track_id\":\"" << t.track_id << "\","
       << "\"var_alt\":" << t.var_alt << ","
       << "\"var_lat\":" << t.var_lat << ","
       << "\"var_lon\":" << t.var_lon
       << "}";
}

}  // namespace titan::edge

int main() {
    using namespace titan::edge;

    // Multi-modal corroborated track (EO + IR + SAR + MTI)
    std::vector<SensorObservation> corroborated = {
        {Modality::EO,  "TITAN-EO-01",  10, 38.681200, -121.356100, 42.5, 1.0e-10, 1.0e-10, 1.5, 0.88, "maritime_vessel"},
        {Modality::IR,  "TITAN-IR-02",  11, 38.681205, -121.356095, 42.1, 1.4e-10, 1.4e-10, 2.0, 0.82, "maritime_vessel"},
        {Modality::SAR, "TITAN-SAR-03", 12, 38.681198, -121.356104, 42.8, 0.8e-10, 0.8e-10, 1.2, 0.91, "maritime_vessel"},
        {Modality::MTI, "TITAN-MTI-04", 13, 38.681202, -121.356098, 42.4, 1.2e-10, 1.2e-10, 1.8, 0.79, "maritime_vessel"}
    };

    // Single-modality uncorroborated track (EO only — must be rejected by Deontic Gate)
    std::vector<SensorObservation> uncorroborated = {
        {Modality::EO, "TITAN-EO-01", 14, 38.700000, -121.400000, 50.0, 9.0e-9, 9.0e-9, 12.0, 0.61, "unidentified_vehicle"}
    };

    FusedTrack t1 = fuse_covariance_intersection("TRK-2026-0001", corroborated);
    FusedTrack t2 = fuse_covariance_intersection("TRK-2026-0002", uncorroborated);

    std::cout << "[";
    emit_track_json(t1, std::cout);
    std::cout << ",";
    emit_track_json(t2, std::cout);
    std::cout << "]\n";
    return 0;
}
