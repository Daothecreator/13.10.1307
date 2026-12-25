#include "../c11/alphabet_control_manifold.h"

#include <openssl/evp.h>
#include <openssl/crypto.h>
#include <openssl/sha.h>
#include <dlfcn.h>

#include <array>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace igwel::dv_strap1 {

/* Minimal runtime-linked SQLite3 ABI so binary runs cleanly against system libsqlite3.so.0 */
struct sqlite3;
struct sqlite3_stmt;

constexpr int SQLITE_OK_CODE = 0;
constexpr int SQLITE_ROW_CODE = 100;
constexpr int SQLITE_DONE_CODE = 101;

class Sqlite3Runtime {
public:
    using open_fn = int (*)(const char*, sqlite3**);
    using close_fn = int (*)(sqlite3*);
    using exec_fn = int (*)(sqlite3*, const char*, int (*)(void*, int, char**, char**), void*, char**);
    using free_fn = void (*)(void*);
    using prepare_v2_fn = int (*)(sqlite3*, const char*, int, sqlite3_stmt**, const char**);
    using bind_text_fn = int (*)(sqlite3_stmt*, int, const char*, int, void (*)(void*));
    using bind_int64_fn = int (*)(sqlite3_stmt*, int, int64_t);
    using step_fn = int (*)(sqlite3_stmt*);
    using column_text_fn = const unsigned char* (*)(sqlite3_stmt*, int);
    using column_int64_fn = int64_t (*)(sqlite3_stmt*, int);
    using finalize_fn = int (*)(sqlite3_stmt*);
    using errmsg_fn = const char* (*)(sqlite3*);

    open_fn open{};
    close_fn close{};
    exec_fn exec{};
    free_fn free_mem{};
    prepare_v2_fn prepare_v2{};
    bind_text_fn bind_text{};
    bind_int64_fn bind_int64{};
    step_fn step{};
    column_text_fn column_text{};
    column_int64_fn column_int64{};
    finalize_fn finalize{};
    errmsg_fn errmsg{};

    Sqlite3Runtime() {
        handle_ = dlopen("libsqlite3.so.0", RTLD_NOW);
        if (!handle_) {
            handle_ = dlopen("libsqlite3.so", RTLD_NOW);
        }
        if (!handle_) {
            throw std::runtime_error("Failed to load libsqlite3.so.0");
        }
        open = load_sym<open_fn>("sqlite3_open");
        close = load_sym<close_fn>("sqlite3_close");
        exec = load_sym<exec_fn>("sqlite3_exec");
        free_mem = load_sym<free_fn>("sqlite3_free");
        prepare_v2 = load_sym<prepare_v2_fn>("sqlite3_prepare_v2");
        bind_text = load_sym<bind_text_fn>("sqlite3_bind_text");
        bind_int64 = load_sym<bind_int64_fn>("sqlite3_bind_int64");
        step = load_sym<step_fn>("sqlite3_step");
        column_text = load_sym<column_text_fn>("sqlite3_column_text");
        column_int64 = load_sym<column_int64_fn>("sqlite3_column_int64");
        finalize = load_sym<finalize_fn>("sqlite3_finalize");
        errmsg = load_sym<errmsg_fn>("sqlite3_errmsg");
    }

    ~Sqlite3Runtime() {
        if (handle_) {
            dlclose(handle_);
        }
    }

private:
    void* handle_{nullptr};

    template <typename T>
    T load_sym(const char* name) {
        void* sym = dlsym(handle_, name);
        if (!sym) {
            throw std::runtime_error(std::string("Missing SQLite3 symbol: ") + name);
        }
        return reinterpret_cast<T>(sym);
    }
};

enum class EnclaveBit : uint32_t {
    STRAP1          = 1u << 0,
    STRAPSO_AUTH    = 1u << 1,
    RLI_ALI_CDS     = 1u << 2,
    DIFG_SII_SY     = 1u << 3,
    GCHQ_ANALYST    = 1u << 4,
    JTRIG_DESKTOP   = 1u << 5,
    HIGHNOTE_CNE    = 1u << 6,
    COPPERHEAD_CNE  = 1u << 7,
    MI5_NEXUS_BSS   = 1u << 8,
    MI6_CADDIS_SIS  = 1u << 9
};

struct SecurityLabel {
    bool dv_vetted;
    uint32_t compartment_mask;
    uint8_t integrity_tier;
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

inline std::string to_hex(const uint8_t* data, size_t len) {
    std::ostringstream oss;
    oss << std::hex << std::setfill('0');
    for (size_t i = 0; i < len; ++i) {
        oss << std::setw(2) << static_cast<unsigned int>(data[i]);
    }
    return oss.str();
}

inline std::vector<uint8_t> from_hex(std::string_view hex) {
    if (hex.size() % 2 != 0) {
        throw std::runtime_error("Invalid hex string length");
    }
    std::vector<uint8_t> out(hex.size() / 2);
    for (size_t i = 0; i < out.size(); ++i) {
        auto nibble = [](char c) -> uint8_t {
            if (c >= '0' && c <= '9') return static_cast<uint8_t>(c - '0');
            if (c >= 'a' && c <= 'f') return static_cast<uint8_t>(c - 'a' + 10);
            if (c >= 'A' && c <= 'F') return static_cast<uint8_t>(c - 'A' + 10);
            throw std::runtime_error("Invalid hex character");
        };
        out[i] = static_cast<uint8_t>((nibble(hex[2 * i]) << 4) | nibble(hex[2 * i + 1]));
    }
    return out;
}

inline std::string sha256_hex(std::string_view data) {
    std::array<uint8_t, PCR_DIGEST_LEN> digest{};
    acm_sha256(reinterpret_cast<const uint8_t*>(data.data()), data.size(), digest.data());
    return to_hex(digest.data(), digest.size());
}

inline std::string ed25519_sign_hex(EVP_PKEY* priv_key, std::string_view msg) {
    EVP_MD_CTX* ctx = EVP_MD_CTX_new();
    if (!ctx) throw std::runtime_error("EVP_MD_CTX_new failed");
    std::array<uint8_t, ED25519_SIG_LEN> sig{};
    size_t sig_len = sig.size();
    if (EVP_DigestSignInit(ctx, nullptr, nullptr, nullptr, priv_key) != 1 ||
        EVP_DigestSign(ctx, sig.data(), &sig_len,
                       reinterpret_cast<const uint8_t*>(msg.data()), msg.size()) != 1) {
        EVP_MD_CTX_free(ctx);
        throw std::runtime_error("Ed25519 sign failed");
    }
    EVP_MD_CTX_free(ctx);
    return to_hex(sig.data(), sig_len);
}

inline EVP_PKEY* load_ed25519_priv_hex(std::string_view priv_hex) {
    auto raw = from_hex(priv_hex);
    if (raw.size() != 32) throw std::runtime_error("Ed25519 private key must be 32 bytes");
    EVP_PKEY* key = EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519, nullptr, raw.data(), raw.size());
    if (!key) throw std::runtime_error("EVP_PKEY_new_raw_private_key failed");
    return key;
}

inline EVP_PKEY* load_ed25519_pub_hex(std::string_view pub_hex) {
    auto raw = from_hex(pub_hex);
    if (raw.size() != 32) throw std::runtime_error("Ed25519 public key must be 32 bytes");
    EVP_PKEY* key = EVP_PKEY_new_raw_public_key(EVP_PKEY_ED25519, nullptr, raw.data(), raw.size());
    if (!key) throw std::runtime_error("EVP_PKEY_new_raw_public_key failed");
    return key;
}

inline uint32_t parse_enclave_name(std::string_view name) {
    uint32_t base = static_cast<uint32_t>(EnclaveBit::STRAP1);
    if (name == "STRAPSO_AUTH")   return base | static_cast<uint32_t>(EnclaveBit::STRAPSO_AUTH);
    if (name == "RLI_ALI_CDS")    return base | static_cast<uint32_t>(EnclaveBit::RLI_ALI_CDS);
    if (name == "DIFG_SII_SY")    return base | static_cast<uint32_t>(EnclaveBit::DIFG_SII_SY);
    if (name == "GCHQ_ANALYST")   return base | static_cast<uint32_t>(EnclaveBit::GCHQ_ANALYST);
    if (name == "JTRIG_DESKTOP")  return base | static_cast<uint32_t>(EnclaveBit::JTRIG_DESKTOP);
    if (name == "HIGHNOTE_CNE")   return base | static_cast<uint32_t>(EnclaveBit::HIGHNOTE_CNE);
    if (name == "COPPERHEAD_CNE") return base | static_cast<uint32_t>(EnclaveBit::COPPERHEAD_CNE);
    if (name == "MI5_NEXUS_BSS")  return base | static_cast<uint32_t>(EnclaveBit::MI5_NEXUS_BSS);
    if (name == "MI6_CADDIS_SIS") return base | static_cast<uint32_t>(EnclaveBit::MI6_CADDIS_SIS);
    throw std::runtime_error("Unknown enclave identifier: " + std::string(name));
}

inline void initialize_worm_ledger(Sqlite3Runtime& sql, sqlite3* db) {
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
            payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256) = 64),
            prev_chain_hash TEXT NOT NULL CHECK (length(prev_chain_hash) = 64),
            chain_hash TEXT NOT NULL UNIQUE CHECK (length(chain_hash) = 64),
            status_code INTEGER NOT NULL,
            ed25519_signature TEXT NOT NULL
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
    if (sql.exec(db, schema_sql, nullptr, nullptr, &err_msg) != SQLITE_OK_CODE) {
        std::string err = err_msg ? err_msg : "Unknown SQLite error";
        if (err_msg) sql.free_mem(err_msg);
        throw std::runtime_error("WORM initialization failed: " + err);
    }
}

struct WormCommitResult {
    int64_t seq_id;
    std::string prev_chain_hash;
    std::string chain_hash;
    std::string ed25519_receipt;
};

inline WormCommitResult append_worm_entry(
    Sqlite3Runtime& sql,
    sqlite3* db,
    EVP_PKEY* gateway_priv_key,
    std::string_view utc_timestamp,
    std::string_view source_enclave,
    std::string_view target_enclave,
    uint32_t compartment_mask,
    bool strapso_cosigned,
    std::string_view strapso_key_id,
    std::string_view payload_sha256,
    int status_code
) {
    std::string prev_hash(64, '0');
    {
        sqlite3_stmt* stmt = nullptr;
        const char* q = "SELECT chain_hash FROM igwel_dv_strap1_worm_ledger ORDER BY seq_id DESC LIMIT 1;";
        if (sql.prepare_v2(db, q, -1, &stmt, nullptr) != SQLITE_OK_CODE) {
            throw std::runtime_error(sql.errmsg(db));
        }
        if (sql.step(stmt) == SQLITE_ROW_CODE) {
            const unsigned char* txt = sql.column_text(stmt, 0);
            if (txt) prev_hash = reinterpret_cast<const char*>(txt);
        }
        sql.finalize(stmt);
    }

    std::ostringstream preimage;
    preimage << prev_hash << "|" << utc_timestamp << "|" << source_enclave << "|"
             << target_enclave << "|" << compartment_mask << "|" << strapso_key_id << "|"
             << payload_sha256 << "|" << status_code;
    std::string chain_hash = sha256_hex(preimage.str());
    std::string receipt = ed25519_sign_hex(gateway_priv_key, chain_hash);

    sqlite3_stmt* ins = nullptr;
    const char* ins_sql =
        "INSERT INTO igwel_dv_strap1_worm_ledger "
        "(utc_timestamp, source_enclave, target_enclave, compartment_mask, strapso_cosigned, "
        " payload_sha256, prev_chain_hash, chain_hash, status_code, ed25519_signature) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);";
    if (sql.prepare_v2(db, ins_sql, -1, &ins, nullptr) != SQLITE_OK_CODE) {
        throw std::runtime_error(sql.errmsg(db));
    }

    auto transient = reinterpret_cast<void (*)(void*)>(-1);
    sql.bind_text(ins, 1, utc_timestamp.data(), static_cast<int>(utc_timestamp.size()), transient);
    sql.bind_text(ins, 2, source_enclave.data(), static_cast<int>(source_enclave.size()), transient);
    sql.bind_text(ins, 3, target_enclave.data(), static_cast<int>(target_enclave.size()), transient);
    sql.bind_int64(ins, 4, static_cast<int64_t>(compartment_mask));
    sql.bind_int64(ins, 5, strapso_cosigned ? 1 : 0);
    sql.bind_text(ins, 6, payload_sha256.data(), static_cast<int>(payload_sha256.size()), transient);
    sql.bind_text(ins, 7, prev_hash.data(), static_cast<int>(prev_hash.size()), transient);
    sql.bind_text(ins, 8, chain_hash.data(), static_cast<int>(chain_hash.size()), transient);
    sql.bind_int64(ins, 9, static_cast<int64_t>(status_code));
    sql.bind_text(ins, 10, receipt.data(), static_cast<int>(receipt.size()), transient);

    if (sql.step(ins) != SQLITE_DONE_CODE) {
        std::string err = sql.errmsg(db);
        sql.finalize(ins);
        throw std::runtime_error("WORM insert failed: " + err);
    }
    sql.finalize(ins);

    int64_t seq_id = 0;
    {
        sqlite3_stmt* id_stmt = nullptr;
        if (sql.prepare_v2(db, "SELECT last_insert_rowid();", -1, &id_stmt, nullptr) == SQLITE_OK_CODE) {
            if (sql.step(id_stmt) == SQLITE_ROW_CODE) {
                seq_id = sql.column_int64(id_stmt, 0);
            }
            sql.finalize(id_stmt);
        }
    }

    return WormCommitResult{seq_id, prev_hash, chain_hash, receipt};
}

inline int run_self_test(const std::string& db_path) {
    Sqlite3Runtime sql;
    sqlite3* db = nullptr;
    if (sql.open(db_path.c_str(), &db) != SQLITE_OK_CODE) {
        throw std::runtime_error("Failed to open SQLite DB: " + db_path);
    }
    initialize_worm_ledger(sql, db);

    /* Generate ephemeral gateway Ed25519 key */
    EVP_PKEY_CTX* kctx = EVP_PKEY_CTX_new_id(EVP_PKEY_ED25519, nullptr);
    EVP_PKEY* gw_key = nullptr;
    if (!kctx || EVP_PKEY_keygen_init(kctx) != 1 || EVP_PKEY_keygen(kctx, &gw_key) != 1) {
        throw std::runtime_error("Failed to generate gateway Ed25519 key");
    }
    EVP_PKEY_CTX_free(kctx);

    /* Verify MLS Lattice invariants */
    SecurityLabel gchq{true, parse_enclave_name("GCHQ_ANALYST"), 2};
    SecurityLabel difg{true, parse_enclave_name("DIFG_SII_SY") | static_cast<uint32_t>(EnclaveBit::GCHQ_ANALYST), 1};
    SecurityLabel highnote{true, parse_enclave_name("HIGHNOTE_CNE"), 1};
    SecurityLabel mi5{true, parse_enclave_name("MI5_NEXUS_BSS"), 2};
    SecurityLabel mi6{true, parse_enclave_name("MI6_CADDIS_SIS"), 2};

    if (!check_mls_flow(gchq, difg, false)) throw std::runtime_error("Expected GCHQ -> DIFG_SII_SY allowed");
    if (check_mls_flow(gchq, highnote, false)) throw std::runtime_error("Expected GCHQ -> HIGHNOTE_CNE denied without TPI");
    if (!check_mls_flow(gchq, highnote, true)) throw std::runtime_error("Expected GCHQ -> HIGHNOTE_CNE allowed with TPI");
    if (check_mls_flow(mi5, mi6, false)) throw std::runtime_error("Expected MI5 -> MI6 denied without STRAPSO CDS");
    if (!check_mls_flow(mi5, mi6, true)) throw std::runtime_error("Expected MI5 -> MI6 allowed with STRAPSO CDS");

    /* Verify C11 control-manifold integration */
    ALTSChannelContext alts{100, 1ULL, true};
    if (!verify_alts_frame(&alts, 105) || verify_alts_frame(&alts, 105)) {
        throw std::runtime_error("C11 ALTS replay guard integration failed");
    }

    /* Persist WORM record and verify SQLSTATE 55000 trigger rejects UPDATE & DELETE */
    std::string p_hash = sha256_hex("IGWEL_CDS_SELFTEST_PAYLOAD");
    auto res = append_worm_entry(
        sql, db, gw_key, "2026-11-20T20:45:57Z", "GCHQ_ANALYST", "DIFG_SII_SY",
        difg.compartment_mask, true, "STRAPSO-ROOT-01", p_hash, 200
    );

    char* err_msg = nullptr;
    int upd_rc = sql.exec(db, "UPDATE igwel_dv_strap1_worm_ledger SET status_code = 404 WHERE seq_id = 1;", nullptr, nullptr, &err_msg);
    std::string upd_err = err_msg ? err_msg : "";
    if (err_msg) sql.free_mem(err_msg);
    if (upd_rc == SQLITE_OK_CODE || upd_err.find("SQLSTATE 55000") == std::string::npos) {
        throw std::runtime_error("WORM UPDATE trigger failed to abort with SQLSTATE 55000");
    }

    err_msg = nullptr;
    int del_rc = sql.exec(db, "DELETE FROM igwel_dv_strap1_worm_ledger WHERE seq_id = 1;", nullptr, nullptr, &err_msg);
    std::string del_err = err_msg ? err_msg : "";
    if (err_msg) sql.free_mem(err_msg);
    if (del_rc == SQLITE_OK_CODE || del_err.find("SQLSTATE 55000") == std::string::npos) {
        throw std::runtime_error("WORM DELETE trigger failed to abort with SQLSTATE 55000");
    }

    std::cout << "{\"status\":\"OK\",\"worm_seq_id\":" << res.seq_id
              << ",\"chain_hash\":\"" << res.chain_hash
              << "\",\"ed25519_receipt\":\"" << res.ed25519_receipt
              << "\",\"worm_update_blocked\":true,\"worm_delete_blocked\":true}\n";

    EVP_PKEY_free(gw_key);
    sql.close(db);
    return 0;
}

} // namespace igwel::dv_strap1

int main(int argc, char** argv) {
    using namespace igwel::dv_strap1;
    try {
        if (argc < 2) {
            std::cerr << "Usage: igwel_strap1_cds_guard --self-test <db_path>\n"
                      << "       igwel_strap1_cds_guard --evaluate <db_path> <gw_priv_hex> <utc_ts> "
                      << "<src_enclave> <dst_enclave> <src_tier> <dst_tier> <strapso_cosigned:0|1> "
                      << "<strapso_key_id> <payload_sha256>\n";
            return 2;
        }
        std::string mode = argv[1];
        if (mode == "--self-test") {
            std::string db_path = (argc >= 3) ? argv[2] : ":memory:";
            return run_self_test(db_path);
        }
        if (mode == "--evaluate") {
            if (argc < 12) {
                std::cerr << "Missing arguments for --evaluate\n";
                return 2;
            }
            std::string db_path = argv[2];
            std::string gw_priv_hex = argv[3];
            std::string utc_ts = argv[4];
            std::string src_enc = argv[5];
            std::string dst_enc = argv[6];
            uint8_t src_tier = static_cast<uint8_t>(std::stoi(argv[7]));
            uint8_t dst_tier = static_cast<uint8_t>(std::stoi(argv[8]));
            bool strapso_cosigned = (std::string_view(argv[9]) == "1");
            std::string strapso_key_id = argv[10];
            std::string payload_sha256 = argv[11];

            SecurityLabel subject{true, parse_enclave_name(src_enc), src_tier};
            SecurityLabel target{true, parse_enclave_name(dst_enc), dst_tier};
            bool allowed = check_mls_flow(subject, target, strapso_cosigned);
            int status_code = allowed ? 200 : 403;

            Sqlite3Runtime sql;
            sqlite3* db = nullptr;
            if (sql.open(db_path.c_str(), &db) != SQLITE_OK_CODE) {
                throw std::runtime_error("Failed to open SQLite DB: " + db_path);
            }
            initialize_worm_ledger(sql, db);
            EVP_PKEY* gw_key = load_ed25519_priv_hex(gw_priv_hex);

            auto res = append_worm_entry(
                sql, db, gw_key, utc_ts, src_enc, dst_enc,
                subject.compartment_mask | target.compartment_mask,
                strapso_cosigned, strapso_key_id, payload_sha256, status_code
            );

            std::cout << "{\"mls_allowed\":" << (allowed ? "true" : "false")
                      << ",\"status_code\":" << status_code
                      << ",\"worm_seq_id\":" << res.seq_id
                      << ",\"prev_chain_hash\":\"" << res.prev_chain_hash
                      << "\",\"chain_hash\":\"" << res.chain_hash
                      << "\",\"ed25519_receipt\":\"" << res.ed25519_receipt << "\"}\n";

            EVP_PKEY_free(gw_key);
            sql.close(db);
            return allowed ? 0 : 1;
        }
        std::cerr << "Unknown mode: " << mode << "\n";
        return 2;
    } catch (const std::exception& ex) {
        std::cerr << "{\"error\":\"" << ex.what() << "\"}\n";
        return 3;
    }
}
