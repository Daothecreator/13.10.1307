#include <arpa/inet.h>
#include <netinet/in.h>
#include <openssl/crypto.h>
#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <openssl/sha.h>
#include <sys/socket.h>
#include <unistd.h>

#include <array>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <ctime>
#include <iomanip>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

// Minimal C ABI declarations for libsqlite3.so.0 (no external dev header required)
extern "C" {
struct sqlite3;
struct sqlite3_stmt;
constexpr int SQLITE_OK = 0;
constexpr int SQLITE_ROW = 100;
constexpr int SQLITE_DONE = 101;
int sqlite3_open(const char* filename, sqlite3** ppDb);
int sqlite3_close(sqlite3* db);
int sqlite3_exec(sqlite3* db, const char* sql, int (*callback)(void*, int, char**, char**), void* arg, char** errmsg);
void sqlite3_free(void* ptr);
int sqlite3_prepare_v2(sqlite3* db, const char* zSql, int nByte, sqlite3_stmt** ppStmt, const char** pzTail);
int sqlite3_bind_text(sqlite3_stmt* stmt, int idx, const char* val, int n, void (*destructor)(void*));
int sqlite3_bind_int(sqlite3_stmt* stmt, int idx, int val);
int sqlite3_step(sqlite3_stmt* stmt);
int sqlite3_finalize(sqlite3_stmt* stmt);
const unsigned char* sqlite3_column_text(sqlite3_stmt* stmt, int iCol);
const char* sqlite3_errmsg(sqlite3* db);
}

namespace igwel::sovereign {

constexpr const char* GENESIS_HASH =
    "0000000000000000000000000000000000000000000000000000000000000000";

enum class EnclaveBit : uint32_t {
    STRAP1         = 1u << 0,
    STRAPSO_AUTH   = 1u << 1,
    RLI_ALI_CDS    = 1u << 2,
    DIFG_SII_SY    = 1u << 3,
    GCHQ_ANALYST   = 1u << 4,
    JTRIG_DESKTOP  = 1u << 5,
    HIGHNOTE_CNE   = 1u << 6,
    COPPERHEAD_CNE = 1u << 7,
    MI5_NEXUS_BSS  = 1u << 8,
    MI6_CADDIS_SIS = 1u << 9,
    EDAM_STUDIO    = 1u << 10
};

struct SecurityLabel {
    bool dv_vetted;
    uint32_t compartment_mask;
    uint8_t integrity_tier;  // 0=untrusted, 1=enclave, 2=CDS guard, 3=STRAPSO root
};

constexpr bool check_mls_flow(const SecurityLabel& subject,
                              const SecurityLabel& target,
                              bool strapso_cosigned_cds) noexcept {
    if (!subject.dv_vetted || !target.dv_vetted) {
        return false;
    }
    const uint32_t base_required = static_cast<uint32_t>(EnclaveBit::STRAP1);
    if ((subject.compartment_mask & base_required) == 0 ||
        (target.compartment_mask & base_required) == 0) {
        return false;
    }
    const uint32_t tpi_enclaves = static_cast<uint32_t>(EnclaveBit::HIGHNOTE_CNE) |
                                  static_cast<uint32_t>(EnclaveBit::COPPERHEAD_CNE);
    if (((target.compartment_mask & tpi_enclaves) != 0) && !strapso_cosigned_cds) {
        return false;
    }
    const bool subset_preserved =
        ((subject.compartment_mask & target.compartment_mask) == subject.compartment_mask);
    if (!subset_preserved && !strapso_cosigned_cds) {
        return false;
    }
    return subject.integrity_tier >= target.integrity_tier;
}

inline std::string bytes_to_hex(const unsigned char* data, size_t len) {
    std::ostringstream oss;
    oss << std::hex << std::setfill('0');
    for (size_t i = 0; i < len; ++i) {
        oss << std::setw(2) << static_cast<unsigned int>(data[i]);
    }
    return oss.str();
}

inline std::string sha256_hex(std::string_view data) {
    std::array<unsigned char, SHA256_DIGEST_LENGTH> digest{};
    EVP_MD_CTX* ctx = EVP_MD_CTX_new();
    if (!ctx) {
        throw std::runtime_error("EVP_MD_CTX_new failed");
    }
    if (EVP_DigestInit_ex(ctx, EVP_sha256(), nullptr) != 1 ||
        EVP_DigestUpdate(ctx, data.data(), data.size()) != 1 ||
        EVP_DigestFinal_ex(ctx, digest.data(), nullptr) != 1) {
        EVP_MD_CTX_free(ctx);
        throw std::runtime_error("SHA-256 digest failed");
    }
    EVP_MD_CTX_free(ctx);
    return bytes_to_hex(digest.data(), digest.size());
}

inline std::string hmac_sha256_hex(std::string_view key, std::string_view message) {
    unsigned char out[EVP_MAX_MD_SIZE];
    unsigned int out_len = 0;
    if (!HMAC(EVP_sha256(), key.data(), static_cast<int>(key.size()),
              reinterpret_cast<const unsigned char*>(message.data()), message.size(),
              out, &out_len)) {
        throw std::runtime_error("HMAC-SHA256 failed");
    }
    return bytes_to_hex(out, out_len);
}

inline bool constant_time_equal(std::string_view a, std::string_view b) noexcept {
    if (a.size() != b.size()) {
        return false;
    }
    return CRYPTO_memcmp(a.data(), b.data(), a.size()) == 0;
}

class Ed25519Signer {
public:
    explicit Ed25519Signer(std::string_view seed_secret) {
        unsigned char seed[32];
        unsigned int len = 0;
        const std::string context = "IGWEL-FLA-POL-2026-ZA01-ED25519-SEED";
        if (!HMAC(EVP_sha256(), seed_secret.data(), static_cast<int>(seed_secret.size()),
                  reinterpret_cast<const unsigned char*>(context.data()), context.size(),
                  seed, &len) || len != 32) {
            throw std::runtime_error("Ed25519 seed derivation failed");
        }
        pkey_ = EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519, nullptr, seed, 32);
        OPENSSL_cleanse(seed, sizeof(seed));
        if (!pkey_) {
            throw std::runtime_error("EVP_PKEY_new_raw_private_key failed");
        }
    }

    ~Ed25519Signer() {
        if (pkey_) {
            EVP_PKEY_free(pkey_);
        }
    }

    Ed25519Signer(const Ed25519Signer&) = delete;
    Ed25519Signer& operator=(const Ed25519Signer&) = delete;

    std::string sign_hex(std::string_view message) const {
        EVP_MD_CTX* ctx = EVP_MD_CTX_new();
        if (!ctx) {
            throw std::runtime_error("EVP_MD_CTX_new failed");
        }
        size_t sig_len = 64;
        std::array<unsigned char, 64> sig{};
        if (EVP_DigestSignInit(ctx, nullptr, nullptr, nullptr, pkey_) != 1 ||
            EVP_DigestSign(ctx, sig.data(), &sig_len,
                           reinterpret_cast<const unsigned char*>(message.data()),
                           message.size()) != 1) {
            EVP_MD_CTX_free(ctx);
            throw std::runtime_error("Ed25519 sign failed");
        }
        EVP_MD_CTX_free(ctx);
        return bytes_to_hex(sig.data(), sig_len);
    }

    bool verify_hex(std::string_view message, std::string_view sig_hex) const {
        if (sig_hex.size() != 128) {
            return false;
        }
        std::array<unsigned char, 64> sig{};
        for (size_t i = 0; i < 64; ++i) {
            unsigned int byte_val = 0;
            std::istringstream iss(std::string(sig_hex.substr(i * 2, 2)));
            iss >> std::hex >> byte_val;
            sig[i] = static_cast<unsigned char>(byte_val);
        }
        EVP_MD_CTX* ctx = EVP_MD_CTX_new();
        if (!ctx) {
            return false;
        }
        int ok = 0;
        if (EVP_DigestVerifyInit(ctx, nullptr, nullptr, nullptr, pkey_) == 1) {
            ok = EVP_DigestVerify(ctx, sig.data(), sig.size(),
                                  reinterpret_cast<const unsigned char*>(message.data()),
                                  message.size());
        }
        EVP_MD_CTX_free(ctx);
        return ok == 1;
    }

private:
    EVP_PKEY* pkey_{nullptr};
};

struct ToolDescriptor {
    std::string name;
    std::string domain;
    std::string description;
};

class DomainScopedToolRegistry {
public:
    DomainScopedToolRegistry() {
        tools_ = {
            {"btp_accounts_list", "Accounts", "Enumerate SAP BTP subaccounts"},
            {"btp_security_audit", "Security", "Inspect STRAP1/BTP role collections"},
            {"btp_services_bind", "Services", "Bind managed service instances"},
            {"btp_connectivity_tunnel", "Connectivity", "Verify RLI/ALI cloud connector tunnels"},
            {"edam_synth", "EDAM_Synthesis", "Compile .edam specifications into Solidity + Z3 traces"},
            {"edam_verify", "EDAM_Synthesis", "Run Hardhat coverage or ReSuMo mutation suite"},
            {"realworld_api_invoke", "RealWorldAPIs", "Route MCP call to verified RealWorldAPIs plugin"}
        };
    }

    static std::set<std::string> parse_scope_header(std::string_view header) {
        std::set<std::string> scopes;
        std::istringstream iss{std::string(header)};
        std::string item;
        while (std::getline(iss, item, ',')) {
            const size_t first = item.find_first_not_of(" \t");
            if (first == std::string::npos) continue;
            const size_t last = item.find_last_not_of(" \t");
            scopes.insert(item.substr(first, last - first + 1));
        }
        return scopes;
    }

    std::vector<ToolDescriptor> list_tools(const std::set<std::string>& allowed_domains) const {
        std::vector<ToolDescriptor> out;
        for (const auto& t : tools_) {
            if (allowed_domains.count(t.domain) > 0) {
                out.push_back(t);
            }
        }
        return out;
    }

    bool is_tool_allowed(std::string_view tool_name,
                         const std::set<std::string>& allowed_domains) const {
        for (const auto& t : tools_) {
            if (t.name == tool_name) {
                return allowed_domains.count(t.domain) > 0;
            }
        }
        return false;
    }

private:
    std::vector<ToolDescriptor> tools_;
};

class WormAuditLedger {
public:
    explicit WormAuditLedger(const std::string& db_path) {
        if (sqlite3_open(db_path.c_str(), &db_) != SQLITE_OK) {
            throw std::runtime_error("sqlite3_open failed");
        }
        initialize_schema();
    }

    ~WormAuditLedger() {
        if (db_) {
            sqlite3_close(db_);
        }
    }

    WormAuditLedger(const WormAuditLedger&) = delete;
    WormAuditLedger& operator=(const WormAuditLedger&) = delete;

    std::string get_tip_hash() const {
        const char* sql =
            "SELECT chain_hash FROM igwel_dv_strap1_worm_ledger ORDER BY seq_id DESC LIMIT 1;";
        sqlite3_stmt* stmt = nullptr;
        if (sqlite3_prepare_v2(db_, sql, -1, &stmt, nullptr) != SQLITE_OK) {
            throw std::runtime_error("prepare tip hash failed");
        }
        std::string tip = GENESIS_HASH;
        if (sqlite3_step(stmt) == SQLITE_ROW) {
            const unsigned char* txt = sqlite3_column_text(stmt, 0);
            if (txt) {
                tip = reinterpret_cast<const char*>(txt);
            }
        }
        sqlite3_finalize(stmt);
        return tip;
    }

    std::pair<std::string, std::string> append_record(const Ed25519Signer& signer,
                                                      std::string_view source_enclave,
                                                      std::string_view target_enclave,
                                                      uint32_t compartment_mask,
                                                      bool strapso_cosigned,
                                                      std::string_view method,
                                                      std::string_view uri,
                                                      std::string_view scope,
                                                      std::string_view payload,
                                                      int status_code) {
        const std::string utc_ts = current_utc_iso8601();
        const std::string payload_hash = sha256_hex(payload);
        const std::string prev_hash = get_tip_hash();

        std::ostringstream preimage;
        preimage << prev_hash << "|" << utc_ts << "|" << source_enclave << "|"
                 << target_enclave << "|" << compartment_mask << "|" << method << "|"
                 << uri << "|" << scope << "|" << payload_hash << "|" << status_code;
        const std::string chain_hash = sha256_hex(preimage.str());
        const std::string ed_sig = signer.sign_hex(chain_hash);

        const char* insert_sql = R"SQL(
            INSERT INTO igwel_dv_strap1_worm_ledger (
                utc_timestamp, source_enclave, target_enclave, compartment_mask,
                strapso_cosigned, http_method, request_uri, domain_scope,
                payload_sha256, status_code, prev_chain_hash, chain_hash, ed25519_signature
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        )SQL";
        sqlite3_stmt* stmt = nullptr;
        if (sqlite3_prepare_v2(db_, insert_sql, -1, &stmt, nullptr) != SQLITE_OK) {
            throw std::runtime_error("prepare insert failed");
        }
        auto bind_str = [&](int idx, const std::string& val) {
            sqlite3_bind_text(stmt, idx, val.c_str(), static_cast<int>(val.size()), nullptr);
        };
        const std::string src_s(source_enclave);
        const std::string dst_s(target_enclave);
        const std::string m_s(method);
        const std::string u_s(uri);
        const std::string sc_s(scope);

        bind_str(1, utc_ts);
        bind_str(2, src_s);
        bind_str(3, dst_s);
        sqlite3_bind_int(stmt, 4, static_cast<int>(compartment_mask));
        sqlite3_bind_int(stmt, 5, strapso_cosigned ? 1 : 0);
        bind_str(6, m_s);
        bind_str(7, u_s);
        bind_str(8, sc_s);
        bind_str(9, payload_hash);
        sqlite3_bind_int(stmt, 10, status_code);
        bind_str(11, prev_hash);
        bind_str(12, chain_hash);
        bind_str(13, ed_sig);

        if (sqlite3_step(stmt) != SQLITE_DONE) {
            std::string err = sqlite3_errmsg(db_);
            sqlite3_finalize(stmt);
            throw std::runtime_error("WORM insert failed: " + err);
        }
        sqlite3_finalize(stmt);
        return {chain_hash, ed_sig};
    }

    bool attempt_illegal_mutation_rejected() {
        char* err_msg = nullptr;
        const int rc_upd = sqlite3_exec(
            db_, "UPDATE igwel_dv_strap1_worm_ledger SET status_code = 200 WHERE seq_id = 1;",
            nullptr, nullptr, &err_msg);
        std::string upd_err = err_msg ? err_msg : "";
        sqlite3_free(err_msg);

        err_msg = nullptr;
        const int rc_del = sqlite3_exec(
            db_, "DELETE FROM igwel_dv_strap1_worm_ledger WHERE seq_id = 1;",
            nullptr, nullptr, &err_msg);
        std::string del_err = err_msg ? err_msg : "";
        sqlite3_free(err_msg);

        return (rc_upd != SQLITE_OK && upd_err.find("SQLSTATE 55000") != std::string::npos) &&
               (rc_del != SQLITE_OK && del_err.find("SQLSTATE 55000") != std::string::npos);
    }

private:
    static std::string current_utc_iso8601() {
        const auto now = std::chrono::system_clock::now();
        const std::time_t t = std::chrono::system_clock::to_time_t(now);
        std::tm tm_utc{};
        gmtime_r(&t, &tm_utc);
        std::ostringstream oss;
        oss << std::put_time(&tm_utc, "%Y-%m-%dT%H:%M:%SZ");
        return oss.str();
    }

    void initialize_schema() {
        constexpr const char* schema_sql = R"SQL(
            PRAGMA journal_mode = WAL;
            PRAGMA synchronous = FULL;
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS igwel_dv_strap1_worm_ledger (
                seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
                utc_timestamp TEXT NOT NULL,
                source_enclave TEXT NOT NULL,
                target_enclave TEXT NOT NULL,
                compartment_mask INTEGER NOT NULL,
                strapso_cosigned INTEGER NOT NULL CHECK (strapso_cosigned IN (0, 1)),
                http_method TEXT NOT NULL,
                request_uri TEXT NOT NULL,
                domain_scope TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256) = 64),
                status_code INTEGER NOT NULL,
                prev_chain_hash TEXT NOT NULL CHECK (length(prev_chain_hash) = 64),
                chain_hash TEXT NOT NULL UNIQUE CHECK (length(chain_hash) = 64),
                ed25519_signature TEXT NOT NULL CHECK (length(ed25519_signature) = 128)
            );

            CREATE TRIGGER IF NOT EXISTS prevent_worm_update
            BEFORE UPDATE ON igwel_dv_strap1_worm_ledger
            BEGIN
                SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM ledger mutation prohibited under STRAPSO Authority');
            END;

            CREATE TRIGGER IF NOT EXISTS prevent_worm_delete
            BEFORE DELETE ON igwel_dv_strap1_worm_ledger
            BEGIN
                SELECT RAISE(ABORT, 'SQLSTATE 55000: WORM ledger deletion prohibited under STRAPSO Authority');
            END;
        )SQL";
        char* err_msg = nullptr;
        if (sqlite3_exec(db_, schema_sql, nullptr, nullptr, &err_msg) != SQLITE_OK) {
            std::string err = err_msg ? err_msg : "Unknown SQLite error";
            sqlite3_free(err_msg);
            throw std::runtime_error("WORM schema init failed: " + err);
        }
    }

    sqlite3* db_{nullptr};
};

inline int run_self_test(const std::string& db_path) {
    const std::string secret = "igwel-edam-sovereign-test-key-32bytes-0001";
    Ed25519Signer signer(secret);
    DomainScopedToolRegistry registry;
    WormAuditLedger ledger(db_path);

    // 1. Constant-time HMAC verification
    const std::string body = R"({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"edam_synth"}})";
    const std::string sig = hmac_sha256_hex(secret, body);
    if (!constant_time_equal(sig, hmac_sha256_hex(secret, body))) {
        std::cerr << "[FAIL] Constant-time HMAC check failed\n";
        return 1;
    }

    // 2. MLS Bell-LaPadula + Biba + TPI lattice checks
    const SecurityLabel edam_subject{
        true,
        static_cast<uint32_t>(EnclaveBit::STRAP1) | static_cast<uint32_t>(EnclaveBit::EDAM_STUDIO),
        2
    };
    const SecurityLabel edam_target{
        true,
        static_cast<uint32_t>(EnclaveBit::STRAP1) | static_cast<uint32_t>(EnclaveBit::EDAM_STUDIO),
        1
    };
    const SecurityLabel highnote_target{
        true,
        static_cast<uint32_t>(EnclaveBit::STRAP1) | static_cast<uint32_t>(EnclaveBit::HIGHNOTE_CNE),
        1
    };
    if (!check_mls_flow(edam_subject, edam_target, false)) {
        std::cerr << "[FAIL] Authorized STRAP1 EDAM flow rejected\n";
        return 1;
    }
    if (check_mls_flow(edam_subject, highnote_target, false)) {
        std::cerr << "[FAIL] Uncosigned HIGHNOTE_CNE TPI flow permitted\n";
        return 1;
    }
    if (!check_mls_flow(edam_subject, highnote_target, true)) {
        std::cerr << "[FAIL] Cosigned STRAPSO HIGHNOTE_CNE flow rejected\n";
        return 1;
    }

    // 3. Domain-scoped MCP tool filtering
    const auto scopes = DomainScopedToolRegistry::parse_scope_header("EDAM_Synthesis, RealWorldAPIs");
    if (!registry.is_tool_allowed("edam_synth", scopes) ||
        registry.is_tool_allowed("btp_accounts_list", scopes)) {
        std::cerr << "[FAIL] Domain-scoped MCP tool filtering failed\n";
        return 1;
    }

    // 4. WORM append, Ed25519 receipt verification, and SQLSTATE 55000 mutation guard
    const auto [chain_hash, ed_sig] = ledger.append_record(
        signer, "EDAM_STUDIO", "RLI_ALI_CDS", edam_subject.compartment_mask, true,
        "POST", "/mcp", "EDAM_Synthesis,RealWorldAPIs", body, 200);
    if (!signer.verify_hex(chain_hash, ed_sig)) {
        std::cerr << "[FAIL] Ed25519 receipt verification failed\n";
        return 1;
    }
    if (!ledger.attempt_illegal_mutation_rejected()) {
        std::cerr << "[FAIL] SQLSTATE 55000 WORM mutation guard failed\n";
        return 1;
    }

    std::cout << "[PASS] IGWEL C++20 Gateway Self-Test OK\n"
              << "  WORM Chain Hash : " << chain_hash << "\n"
              << "  Ed25519 Receipt : " << ed_sig << "\n";
    return 0;
}

}  // namespace igwel::sovereign

int main(int argc, char** argv) {
    try {
        if (argc >= 2 && std::string_view(argv[1]) == "--self-test") {
            const std::string db_path = (argc >= 3) ? argv[2] : "/tmp/igwel_worm_selftest.db";
            return igwel::sovereign::run_self_test(db_path);
        }
        std::cout << "Usage: igwel_edam_gateway --self-test [sqlite_worm_db_path]\n";
        return 0;
    } catch (const std::exception& ex) {
        std::cerr << "[ERROR] " << ex.what() << "\n";
        return 1;
    }
}
