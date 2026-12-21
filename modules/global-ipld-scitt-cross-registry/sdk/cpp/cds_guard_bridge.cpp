#include <cstdint>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>

struct SecurityLabel {
    bool dv_cleared;
    uint32_t compartment_mask;
    uint8_t strap_tier;
};

struct DualRailSignal {
    bool t;
    bool f;
    bool is_hazard() const { return t && f; }
    bool is_valid() const { return t ^ f; }
};

inline bool muller_c(bool a, bool b, bool y) {
    return (a && b) || ((a || b) && y);
}

inline bool check_mls_flow(const SecurityLabel& s, const SecurityLabel& t, bool strapso_cosigned) {
    if (strapso_cosigned) return true;
    bool dv_dom = (!s.dv_cleared) || t.dv_cleared;
    bool mask_sub = (s.compartment_mask & t.compartment_mask) == s.compartment_mask;
    bool tier_dom = s.strap_tier <= t.strap_tier;
    return dv_dom && mask_sub && tier_dom;
}

int main() {
    SecurityLabel s_enclave{true, 0x00000003u, 1u};
    SecurityLabel t_frontier{true, 0x0000000Fu, 2u};
    SecurityLabel t_untrusted{false, 0x00000001u, 0u};

    DualRailSignal bio{true, false};
    DualRailSignal dig{false, true};
    bool sync_ack = muller_c(bio.is_valid(), dig.is_valid(), false);
    bool no_hazard = !bio.is_hazard() && !dig.is_hazard();

    bool route_dominant = check_mls_flow(s_enclave, t_frontier, false);
    bool route_blocked  = check_mls_flow(s_enclave, t_untrusted, false);
    bool route_cosigned = check_mls_flow(s_enclave, t_untrusted, true);

    bool ok = sync_ack && no_hazard && route_dominant && (!route_blocked) && route_cosigned;
    std::cout << "{"
              << "\"cpp20_cds_guard_ok\":" << (ok ? "true" : "false") << ","
              << "\"sync_ack\":" << (sync_ack ? "true" : "false") << ","
              << "\"route_dominant\":" << (route_dominant ? "true" : "false") << ","
              << "\"route_blocked\":" << (route_blocked ? "true" : "false") << ","
              << "\"route_cosigned\":" << (route_cosigned ? "true" : "false")
              << "}" << std::endl;
    return ok ? 0 : 1;
}
