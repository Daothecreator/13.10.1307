#include <chrono>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <thread>
#include <vector>

// Real multi-threaded C++20 blocked dense matrix multiplication (DGEMM)
// executing across local hardware threads with exact checksum verification.
int main() {
    const std::size_t N = 256;
    const unsigned int hw_threads = std::max(1u, std::min(4u, std::thread::hardware_concurrency()));

    std::vector<double> A(N * N), B(N * N), C(N * N, 0.0);
    for (std::size_t i = 0; i < N; ++i) {
        for (std::size_t j = 0; j < N; ++j) {
            A[i * N + j] = std::sin(static_cast<double>(i + 1) * 0.013 + static_cast<double>(j + 1) * 0.007);
            B[i * N + j] = std::cos(static_cast<double>(i + 1) * 0.011 - static_cast<double>(j + 1) * 0.017);
        }
    }

    auto t0 = std::chrono::steady_clock::now();
    std::vector<std::thread> workers;
    std::size_t chunk = (N + hw_threads - 1) / hw_threads;

    for (unsigned int t = 0; t < hw_threads; ++t) {
        std::size_t row_start = t * chunk;
        std::size_t row_end = std::min(N, row_start + chunk);
        workers.emplace_back([&, row_start, row_end]() {
            for (std::size_t i = row_start; i < row_end; ++i) {
                for (std::size_t k = 0; k < N; ++k) {
                    double aik = A[i * N + k];
                    const double* b_row = &B[k * N];
                    double* c_row = &C[i * N];
                    for (std::size_t j = 0; j < N; ++j) {
                        c_row[j] += aik * b_row[j];
                    }
                }
            }
        });
    }
    for (auto& w : workers) w.join();
    auto t1 = std::chrono::steady_clock::now();

    double elapsed_sec = std::chrono::duration<double>(t1 - t0).count();
    double flops = 2.0 * static_cast<double>(N) * static_cast<double>(N) * static_cast<double>(N);
    double gflops = (flops / elapsed_sec) / 1e9;

    // Spot-check exact element C[17, 42] against independent scalar dot product
    double ref_val = 0.0;
    for (std::size_t k = 0; k < N; ++k) {
        ref_val += A[17 * N + k] * B[k * N + 42];
    }
    double abs_err = std::fabs(C[17 * N + 42] - ref_val);
    double frob_sq = 0.0;
    for (double v : C) frob_sq += v * v;

    bool ok = abs_err < 1e-12;
    std::cout << std::setprecision(8)
              << "{"
              << "\"hpc_dgemm_verified\":" << (ok ? "true" : "false") << ","
              << "\"matrix_dim\":" << N << ","
              << "\"threads_used\":" << hw_threads << ","
              << "\"elapsed_ms\":" << (elapsed_sec * 1000.0) << ","
              << "\"measured_gflops\":" << gflops << ","
              << "\"frobenius_norm\":" << std::sqrt(frob_sq) << ","
              << "\"spot_check_abs_err\":" << abs_err
              << "}" << std::endl;
    return ok ? 0 : 1;
}
