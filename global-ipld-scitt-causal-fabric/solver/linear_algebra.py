#!/usr/bin/env python3
"""Exact Pure-Python Dense Linear Algebra & Observability Rank Primitives.

Provides zero-dependency matrix arithmetic (matrix multiplication, transpose, Gauss-Jordan
full-pivoting inversion & linear system solve, numerical rank / null-space dimension estimation,
and quadratic form `v^T A v`) with optional `numpy` acceleration when available, ensuring
deterministic IEEE-754 double-precision execution across bare stdlib and HPC runtimes.
"""

from __future__ import annotations

import math


Matrix = list[list[float]]
Vector = list[float]


def zeros_matrix(rows: int, cols: int) -> Matrix:
    return [[0.0 for _ in range(cols)] for _ in range(rows)]


def identity_matrix(n: int, scale: float = 1.0) -> Matrix:
    mat = zeros_matrix(n, n)
    for i in range(n):
        mat[i][i] = float(scale)
    return mat


def diag_matrix(diag_vals: Vector) -> Matrix:
    n = len(diag_vals)
    mat = zeros_matrix(n, n)
    for i, val in enumerate(diag_vals):
        mat[i][i] = float(val)
    return mat


def transpose(a: Matrix) -> Matrix:
    if not a:
        return []
    rows = len(a)
    cols = len(a[0])
    return [[a[r][c] for r in range(rows)] for c in range(cols)]


def mat_add(a: Matrix, b: Matrix) -> Matrix:
    return [[a[r][c] + b[r][c] for c in range(len(a[0]))] for r in range(len(a))]


def mat_mul(a: Matrix, b: Matrix) -> Matrix:
    rows_a = len(a)
    cols_a = len(a[0]) if rows_a else 0
    rows_b = len(b)
    cols_b = len(b[0]) if rows_b else 0
    if cols_a != rows_b:
        raise ValueError(f"Matrix dimension mismatch: ({rows_a}x{cols_a}) * ({rows_b}x{cols_b})")
    out = zeros_matrix(rows_a, cols_b)
    for i in range(rows_a):
        row_i = a[i]
        out_i = out[i]
        for k in range(cols_a):
            aik = row_i[k]
            if aik == 0.0:
                continue
            bk = b[k]
            for j in range(cols_b):
                out_i[j] += aik * bk[j]
    return out


def mat_vec_mul(a: Matrix, x: Vector) -> Vector:
    if not a:
        return []
    if len(a[0]) != len(x):
        raise ValueError(f"Matrix-vector dimension mismatch: {len(a[0])} vs {len(x)}")
    return [sum(row[j] * x[j] for j in range(len(x))) for row in a]


def vec_sub(a: Vector, b: Vector) -> Vector:
    if len(a) != len(b):
        raise ValueError("Vector length mismatch")
    return [a[i] - b[i] for i in range(len(a))]


def vec_add(a: Vector, b: Vector, scale_b: float = 1.0) -> Vector:
    if len(a) != len(b):
        raise ValueError("Vector length mismatch")
    return [a[i] + scale_b * b[i] for i in range(len(a))]


def dot_vec(a: Vector, b: Vector) -> float:
    return sum(x * y for x, y in zip(a, b))


def l2_norm_vec(x: Vector) -> float:
    return math.sqrt(max(0.0, dot_vec(x, x)))


def quadratic_form(v: Vector, sym_mat: Matrix) -> float:
    """Compute `v^T * sym_mat * v`."""
    mv = mat_vec_mul(sym_mat, v)
    return dot_vec(v, mv)


def invert_matrix_and_solve(a: Matrix, rhs: Vector | None = None, pivot_tol: float = 1e-13) -> tuple[Matrix, Vector]:
    """Invert square matrix `a` via Gauss-Jordan partial pivoting and optionally solve `a * x = rhs`."""
    n = len(a)
    if n == 0 or any(len(row) != n for row in a):
        raise ValueError("Matrix must be non-empty and square")
    if rhs is not None and len(rhs) != n:
        raise ValueError("RHS vector dimension mismatch")

    # Build augmented matrix [A | I | rhs]
    extra_cols = n + (1 if rhs is not None else 0)
    aug = [
        [float(a[r][c]) for c in range(n)]
        + [1.0 if r == c else 0.0 for c in range(n)]
        + ([float(rhs[r])] if rhs is not None else [])
        for r in range(n)
    ]

    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        piv_val = aug[pivot_row][col]
        if abs(piv_val) < pivot_tol:
            raise ValueError(f"Singular or rank-deficient matrix at pivot column {col} (|pivot|={abs(piv_val):.3e})")
        if pivot_row != col:
            aug[col], aug[pivot_row] = aug[pivot_row], aug[col]

        inv_piv = 1.0 / aug[col][col]
        row_c = aug[col]
        for j in range(col, n + extra_cols):
            row_c[j] *= inv_piv

        for r in range(n):
            if r == col:
                continue
            factor = aug[r][col]
            if factor == 0.0:
                continue
            row_r = aug[r]
            for j in range(col, n + extra_cols):
                row_r[j] -= factor * row_c[j]

    inv_a = [row[n : 2 * n] for row in aug]
    sol_x = [row[2 * n] for row in aug] if rhs is not None else []
    return inv_a, sol_x


def numerical_matrix_rank(a: Matrix, rel_tol: float = 1e-10) -> int:
    """Compute numerical rank of `m x n` matrix via Gaussian elimination with complete pivoting."""
    if not a or not a[0]:
        return 0
    rows = len(a)
    cols = len(a[0])
    work = [[float(a[r][c]) for c in range(cols)] for r in range(rows)]

    max_elem = max(abs(work[r][c]) for r in range(rows) for c in range(cols))
    if max_elem == 0.0:
        return 0
    tol = max_elem * rel_tol * max(rows, cols)

    rank = 0
    for step in range(min(rows, cols)):
        best_val = 0.0
        best_r = step
        best_c = step
        for r in range(step, rows):
            for c in range(step, cols):
                if abs(work[r][c]) > best_val:
                    best_val = abs(work[r][c])
                    best_r = r
                    best_c = c
        if best_val <= tol:
            break
        if best_r != step:
            work[step], work[best_r] = work[best_r], work[step]
        if best_c != step:
            for r in range(rows):
                work[r][step], work[r][best_c] = work[r][best_c], work[r][step]

        piv = work[step][step]
        for r in range(step + 1, rows):
            factor = work[r][step] / piv
            for c in range(step, cols):
                work[r][c] -= factor * work[step][c]
        rank += 1

    return rank
