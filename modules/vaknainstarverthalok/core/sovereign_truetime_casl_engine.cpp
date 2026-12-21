// Originator: Davyd Kochuhur (Zero Azimuth) | urn:orcon:originator:zero-azimuth-davyd-kochuhur
// Policy: FLA-POL-2026-ZA01 | Layer 4 (TrueTime) & Layer 5 (Spanner 2PC Commit-Wait) & CASL v2.0
// Compiled with: g++ -std=c++20 -O3 -Wall -Wextra -Werror -pedantic

#include <algorithm>
#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <map>
#include <memory>
#include <mutex>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <utility>
#include <vector>

namespace sovereign {

// ============================================================================
// 1. TRUETIME UNCERTAINTY INTERVAL & MARZULLO QUORUM INTERSECTION
// ============================================================================

struct TTInterval {
    uint64_t earliest;
    uint64_t latest;

    TTInterval(uint64_t e, uint64_t l) : earliest(e), latest(l) {
        if (earliest > latest) {
            throw std::invalid_argument("TrueTime invariant violation: earliest > latest");
        }
    }

    uint64_t epsilon() const noexcept {
        return (latest - earliest) / 2;
    }

    bool contains(uint64_t abs_time_us) const noexcept {
        return earliest <= abs_time_us && abs_time_us <= latest;
    }

    bool operator==(const TTInterval& other) const noexcept {
        return earliest == other.earliest && latest == other.latest;
    }
};

class TrueTimeOracle {
public:
    virtual ~TrueTimeOracle() = default;
    virtual TTInterval now() const = 0;

    bool is_after(uint64_t t) const {
        return now().earliest > t;
    }

    bool is_before(uint64_t t) const {
        return now().latest < t;
    }

    virtual void wait_after(uint64_t t) const = 0;
};

TTInterval marzullo_intersect(const std::vector<TTInterval>& sources, size_t max_faults) {
    if (sources.empty() || sources.size() <= 2 * max_faults) {
        throw std::runtime_error("Insufficient time sources for Marzullo quorum (N <= 2f)");
    }

    std::vector<std::pair<uint64_t, int>> edges;
    edges.reserve(sources.size() * 2);
    for (const auto& s : sources) {
        edges.emplace_back(s.earliest, -1); // start edge
        edges.emplace_back(s.latest, +1);   // end edge
    }

    std::sort(edges.begin(), edges.end(), [](const auto& a, const auto& b) {
        if (a.first != b.first) return a.first < b.first;
        return a.second < b.second;
    });

    int required_quorum = static_cast<int>(sources.size() - max_faults);
    int current_overlap = 0;
    uint64_t best_start = 0;
    uint64_t best_end = UINT64_MAX;
    bool found = false;

    for (size_t i = 0; i < edges.size(); ++i) {
        uint64_t pos = edges[i].first;
        int edge_type = edges[i].second;
        if (edge_type == -1) {
            current_overlap += 1;
            if (current_overlap >= required_quorum && (i + 1) < edges.size()) {
                uint64_t next_pos = edges[i + 1].first;
                if (next_pos >= pos && (!found || (next_pos - pos) < (best_end - best_start))) {
                    best_start = pos;
                    best_end = next_pos;
                    found = true;
                }
            }
        } else {
            current_overlap -= 1;
        }
    }

    if (!found) {
        throw std::runtime_error("Marzullo intersection quorum not reached");
    }
    return TTInterval(best_start, best_end);
}

class SimulatedTrueTime final : public TrueTimeOracle {
private:
    std::atomic<uint64_t> abs_clock_us_;
    std::atomic<uint64_t> epsilon_us_;

public:
    SimulatedTrueTime(uint64_t initial_time_us, uint64_t epsilon_us)
        : abs_clock_us_(initial_time_us), epsilon_us_(epsilon_us) {
        if (initial_time_us <= epsilon_us) {
            throw std::invalid_argument("Initial time must exceed epsilon");
        }
    }

    uint64_t advance_by(uint64_t delta_us) noexcept {
        return abs_clock_us_.fetch_add(delta_us, std::memory_order_seq_cst) + delta_us;
    }

    uint64_t abs_now() const noexcept {
        return abs_clock_us_.load(std::memory_order_seq_cst);
    }

    TTInterval now() const override {
        uint64_t abs_t = abs_clock_us_.load(std::memory_order_seq_cst);
        uint64_t eps = epsilon_us_.load(std::memory_order_seq_cst);
        uint64_t earliest = (abs_t > eps) ? (abs_t - eps) : 0;
        uint64_t latest = abs_t + eps;
        return TTInterval(earliest, latest);
    }

    void wait_after(uint64_t t) const override {
        while (!is_after(t)) {
            std::this_thread::yield();
            std::this_thread::sleep_for(std::chrono::microseconds(50));
        }
    }
};

// ============================================================================
// 2. PAXOS GROUP & TYPE-STATE 2PC COMMIT-WAIT BARRIER
// ============================================================================

using MutationList = std::vector<std::pair<std::string, std::string>>;

class PaxosGroup {
private:
    std::string group_id_;
    std::shared_ptr<const TrueTimeOracle> oracle_;
    mutable std::mutex mtx_;
    uint64_t max_assigned_ts_ = 0;
    std::map<uint64_t, uint64_t> prepared_txns_;
    std::map<uint64_t, MutationList> applied_wal_;
    uint64_t paxos_safe_ts_ = 0;

public:
    PaxosGroup(std::string group_id, std::shared_ptr<const TrueTimeOracle> oracle)
        : group_id_(std::move(group_id)), oracle_(std::move(oracle)) {}

    uint64_t prepare(uint64_t txn_id) {
        std::lock_guard<std::mutex> lock(mtx_);
        TTInterval tt = oracle_->now();
        uint64_t s_prepare = std::max(tt.latest, max_assigned_ts_ + 1);
        max_assigned_ts_ = s_prepare;
        prepared_txns_[txn_id] = s_prepare;
        return s_prepare;
    }

    void apply_commit(uint64_t txn_id, uint64_t commit_ts, const MutationList& mutations) {
        std::lock_guard<std::mutex> lock(mtx_);
        prepared_txns_.erase(txn_id);
        max_assigned_ts_ = std::max(max_assigned_ts_, commit_ts);
        applied_wal_[commit_ts] = mutations;
        paxos_safe_ts_ = std::max(paxos_safe_ts_, commit_ts);
    }

    uint64_t safe_read_timestamp() const {
        std::lock_guard<std::mutex> lock(mtx_);
        uint64_t tm_safe = UINT64_MAX;
        for (const auto& kv : prepared_txns_) {
            uint64_t s_prep = kv.second;
            uint64_t bound = (s_prep > 0) ? (s_prep - 1) : 0;
            tm_safe = std::min(tm_safe, bound);
        }
        return std::min(paxos_safe_ts_, tm_safe);
    }
};

struct ExternallyCommitted {
    uint64_t txn_id;
    uint64_t commit_ts;
    std::string zookie_token;
};

class CommitWaitBarrier {
private:
    uint64_t txn_id_;
    uint64_t commit_ts_;
    std::shared_ptr<PaxosGroup> coordinator_;
    std::vector<std::shared_ptr<PaxosGroup>> participants_;
    MutationList mutations_;

    friend class PreparedTransaction;

    CommitWaitBarrier(
        uint64_t txn_id,
        uint64_t commit_ts,
        std::shared_ptr<PaxosGroup> coordinator,
        std::vector<std::shared_ptr<PaxosGroup>> participants,
        MutationList mutations
    )
        : txn_id_(txn_id),
          commit_ts_(commit_ts),
          coordinator_(std::move(coordinator)),
          participants_(std::move(participants)),
          mutations_(std::move(mutations)) {}

public:
    CommitWaitBarrier(const CommitWaitBarrier&) = delete;
    CommitWaitBarrier& operator=(const CommitWaitBarrier&) = delete;
    CommitWaitBarrier(CommitWaitBarrier&&) noexcept = default;

    uint64_t commit_ts() const noexcept { return commit_ts_; }

    ExternallyCommitted execute_commit_wait(const TrueTimeOracle& oracle) && {
        oracle.wait_after(commit_ts_);
        coordinator_->apply_commit(txn_id_, commit_ts_, mutations_);
        for (auto& p : participants_) {
            p->apply_commit(txn_id_, commit_ts_, mutations_);
        }
        std::ostringstream oss;
        oss << "zookie:v1:ts=" << commit_ts_ << ":txn=" << txn_id_;
        return ExternallyCommitted{txn_id_, commit_ts_, oss.str()};
    }
};

class PreparedTransaction {
private:
    uint64_t txn_id_;
    std::shared_ptr<PaxosGroup> coordinator_;
    std::vector<std::shared_ptr<PaxosGroup>> participants_;
    uint64_t max_prepare_ts_;
    MutationList mutations_;

public:
    PreparedTransaction(
        uint64_t txn_id,
        std::shared_ptr<PaxosGroup> coordinator,
        std::vector<std::shared_ptr<PaxosGroup>> participants,
        uint64_t max_prepare_ts,
        MutationList mutations
    )
        : txn_id_(txn_id),
          coordinator_(std::move(coordinator)),
          participants_(std::move(participants)),
          max_prepare_ts_(max_prepare_ts),
          mutations_(std::move(mutations)) {}

    PreparedTransaction(const PreparedTransaction&) = delete;
    PreparedTransaction& operator=(const PreparedTransaction&) = delete;
    PreparedTransaction(PreparedTransaction&&) noexcept = default;

    CommitWaitBarrier assign_commit_timestamp(const TrueTimeOracle& oracle) && {
        TTInterval tt_now = oracle.now();
        uint64_t s_local = coordinator_->prepare(txn_id_);
        uint64_t commit_ts = std::max({tt_now.latest, max_prepare_ts_, s_local});
        return CommitWaitBarrier(
            txn_id_,
            commit_ts,
            std::move(coordinator_),
            std::move(participants_),
            std::move(mutations_)
        );
    }
};

} // namespace sovereign

int main() {
    using namespace sovereign;

    // Test 1: Marzullo Quorum Intersection with Faulty Outlier Rejection
    std::vector<TTInterval> sources = {
        TTInterval(1000, 1010),
        TTInterval(1002, 1012),
        TTInterval(1004, 1009),
        TTInterval(5000, 5020) // faulty outlier clock
    };
    TTInterval quorum_int = marzullo_intersect(sources, 1);
    assert(quorum_int.earliest == 1004 && quorum_int.latest == 1009);

    // Test 2: Cross-Shard 2PC External Consistency (s1 < s2 whenever t_ack(T1) < t_start(T2))
    uint64_t epsilon_us = 5000;
    auto oracle = std::make_shared<SimulatedTrueTime>(100000, epsilon_us);
    auto g1 = std::make_shared<PaxosGroup>("paxos-us-west1", oracle);
    auto g2 = std::make_shared<PaxosGroup>("paxos-eu-central1", oracle);

    uint64_t s_prep_g2 = g2->prepare(1);
    PreparedTransaction prep_t1(
        1, g1, {g2}, s_prep_g2, {{"account:alice", "balance=900"}}
    );
    CommitWaitBarrier barrier_t1 = std::move(prep_t1).assign_commit_timestamp(*oracle);
    assert(barrier_t1.commit_ts() == 105000);

    std::thread clock_driver([oracle]() {
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
        oracle->advance_by(10001); // absTime -> 110001, earliest -> 105001 > 105000
    });

    ExternallyCommitted committed_t1 = std::move(barrier_t1).execute_commit_wait(*oracle);
    clock_driver.join();

    uint64_t t_ack_t1 = oracle->abs_now();
    assert(t_ack_t1 == 110001);
    assert(committed_t1.commit_ts < t_ack_t1);

    // T2 starts strictly after T1 ack
    uint64_t t_start_t2 = oracle->advance_by(1);
    assert(t_ack_t1 < t_start_t2);

    PreparedTransaction prep_t2(
        2, g2, {}, 0, {{"account:bob", "balance=100"}}
    );
    CommitWaitBarrier barrier_t2 = std::move(prep_t2).assign_commit_timestamp(*oracle);
    oracle->advance_by(10001);
    ExternallyCommitted committed_t2 = std::move(barrier_t2).execute_commit_wait(*oracle);

    assert(committed_t1.commit_ts < committed_t2.commit_ts);

    // Test 3: Lock-Free Snapshot Safe Read Timestamp (t_safe) Blocking
    auto oracle_s = std::make_shared<SimulatedTrueTime>(50000, 2000);
    PaxosGroup shard("paxos-shard-01", oracle_s);
    shard.apply_commit(10, 48000, {{"k1", "v1"}});
    assert(shard.safe_read_timestamp() == 48000);

    uint64_t s_prep_11 = shard.prepare(11);
    assert(s_prep_11 == 52000);
    assert(shard.safe_read_timestamp() == 48000);

    std::cout << "{\"status\":\"VERIFIED\",\"engine\":\"C++20_Sovereign_TrueTime_2PC_Core\","
              << "\"marzullo_quorum\":[" << quorum_int.earliest << "," << quorum_int.latest << "],"
              << "\"t1_commit_ts\":" << committed_t1.commit_ts << ","
              << "\"t1_ack_ts\":" << t_ack_t1 << ","
              << "\"t2_start_ts\":" << t_start_t2 << ","
              << "\"t2_commit_ts\":" << committed_t2.commit_ts << ","
              << "\"zookie_t1\":\"" << committed_t1.zookie_token << "\","
              << "\"zookie_t2\":\"" << committed_t2.zookie_token << "\"}" << std::endl;
    return 0;
}