from __future__ import annotations

import ast
from fractions import Fraction
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import random
import re
import signal
import subprocess
import sys
import threading
import time
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

AI_TRAILER_RE = re.compile(
    r"co-authored-by\s*:.*(copilot|claude|anthropic|openai|codex|cursor|gemini|windsurf|aider|chatgpt|bot\b)",
    re.IGNORECASE,
)

EXPECTED_SNIPPETS = {
    "snippet_1": "O(n)",
    "snippet_2": "O(log n)",
    "snippet_3": "O(n log n)",
    "snippet_4": "O(n^2)",
    "snippet_5": "O(n^3)",
}


# ------------------------------------------------------------------------------
# Utilities: Timeout, Math Verification, Git & AST Telemetry
# ------------------------------------------------------------------------------


class TestTimeoutError(TimeoutError):
    pass


def run_with_timeout(fn: Callable[[], Any], timeout_sec: float) -> tuple[Any, float]:
    """Run fn() with a hard timeout and return (result, elapsed_seconds)."""
    start = time.perf_counter()

    if hasattr(signal, "SIGALRM") and hasattr(signal, "setitimer"):
        def _handler(_signum: int, _frame: Any) -> None:
            raise TestTimeoutError(f"Exceeded time limit ({timeout_sec:.2f}s)")

        old_handler = signal.signal(signal.SIGALRM, _handler)
        signal.setitimer(signal.ITIMER_REAL, timeout_sec)
        try:
            res = fn()
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0.0)
            signal.signal(signal.SIGALRM, old_handler)
        return res, time.perf_counter() - start

    # Cross-platform fallback (Windows)
    box: dict[str, Any] = {}

    def _target() -> None:
        try:
            box["result"] = fn()
        except BaseException as exc:  # noqa: BLE001
            box["error"] = exc

    t = threading.Thread(target=_target, daemon=True)
    t.start()
    t.join(timeout_sec)
    if t.is_alive():
        raise TestTimeoutError(f"Exceeded time limit ({timeout_sec:.2f}s)")
    if "error" in box:
        raise box["error"]
    return box.get("result"), time.perf_counter() - start


def get_student_params(student_id: str) -> dict[str, int]:
    """Independent copy of personalized proof coefficients (prevents tampering)."""
    cleaned = str(student_id).strip()
    digest = int(hashlib.sha256(cleaned.encode("utf-8")).hexdigest(), 16)
    return {
        "a1": 3 + (digest % 7),
        "b1": 10 + ((digest >> 4) % 5) * 5,
        "d1": 20 + ((digest >> 8) % 6) * 20,
        "a2": 3 + ((digest >> 12) % 6),
        "b2": 6 + ((digest >> 16) % 5) * 4,
        "a3": 2 + ((digest >> 20) % 5),
        "b3": 4 + ((digest >> 24) % 5) * 2,
        "d3": 2 + ((digest >> 28) % 5) * 2,
    }


def _to_fraction(val: Any) -> Fraction | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    if isinstance(val, float) and not math.isfinite(val):
        return None
    return Fraction(val) if isinstance(val, int) else Fraction(str(val))


def _to_nonneg_int(val: Any) -> int | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    if isinstance(val, float) and (not math.isfinite(val) or val != int(val)):
        return None
    iv = int(val)
    return iv if iv >= 0 else None


def verify_big_o(witness: Any, a1: int, b1: int, d1: int) -> tuple[bool, str]:
    if not isinstance(witness, (tuple, list)) or len(witness) != 2:
        return False, "big_o_witness must return a (c, n0) tuple"
    c = _to_fraction(witness[0])
    n0 = _to_nonneg_int(witness[1])
    if c is None or n0 is None or c <= 0:
        return False, "big_o_witness requires c > 0 and integer n0 >= 0"
    if c <= a1:
        return False, f"c={witness[0]} is too small for leading term {a1}n^2"
    if n0 == 0:
        return False, f"fails at n=0 ({d1} > 0)"
    # f(n) = (c - a1)n^2 - b1*n - d1 has f(0) < 0 and convex minimum < 0,
    # so f(n) >= 0 for all n >= n0 iff f(n0) >= 0.
    val_at_n0 = (c - a1) * n0 * n0 - b1 * n0 - d1
    if val_at_n0 < 0:
        return False, f"inequality fails at n={n0}"
    return True, "OK"


def verify_big_omega(witness: Any, a2: int, b2: int) -> tuple[bool, str]:
    if not isinstance(witness, (tuple, list)) or len(witness) != 2:
        return False, "big_omega_witness must return a (c, n0) tuple"
    c = _to_fraction(witness[0])
    n0 = _to_nonneg_int(witness[1])
    if c is None or n0 is None or c <= 0:
        return False, "big_omega_witness requires c > 0 and integer n0 >= 0"
    if c >= a2:
        return False, f"c={witness[0]} must be strictly less than {a2}"
    # At n=0, 0 >= 0 holds; for n >= 1, (a2 - c)*n - b2 is strictly increasing.
    check_n = max(1, n0)
    if (a2 - c) * check_n - b2 < 0:
        return False, f"inequality fails at n={check_n}"
    return True, "OK"


def verify_big_theta(witness: Any, a3: int, b3: int, d3: int) -> tuple[bool, str]:
    if not isinstance(witness, (tuple, list)) or len(witness) != 3:
        return False, "big_theta_witness must return a (c1, c2, n0) tuple"
    c1 = _to_fraction(witness[0])
    c2 = _to_fraction(witness[1])
    n0 = _to_nonneg_int(witness[2])
    if c1 is None or c2 is None or n0 is None or c1 <= 0 or c2 <= 0:
        return False, "big_theta_witness requires c1 > 0, c2 > 0, integer n0 >= 0"
    if c2 >= a3:
        return False, f"c2={witness[1]} must be strictly less than {a3}"
    if c1 < a3:
        return False, f"c1={witness[0]} must be >= {a3}"

    # Upper bound: U(n) = (c1 - a3)n^2 + b3*n - d3 >= 0 (strictly increasing for n >= 0)
    if (c1 - a3) * n0 * n0 + b3 * n0 - d3 < 0:
        return False, f"upper bound c1*n^2 fails at n={n0}"

    # Lower bound: L(n) = (a3 - c2)n^2 - b3*n + d3 >= 0 for all integers n >= n0
    A = a3 - c2
    vertex = Fraction(b3, 2 * A)
    candidates = {n0, max(n0, math.floor(vertex)), max(n0, math.ceil(vertex))}
    for k in sorted(candidates):
        if A * k * k - b3 * k + d3 < 0:
            return False, f"lower bound c2*n^2 fails at n={k}"
    return True, "OK"


def normalize_bigo(text: Any) -> str:
    if not isinstance(text, str):
        return ""
    s = " ".join(text.strip().split())
    s = s.replace("O( ", "O(").replace(" )", ")")
    return s


def git_output(args: list[str]) -> str:
    try:
        return subprocess.check_output(
            ["git", *args],
            cwd=str(ROOT),
            stderr=subprocess.DEVNULL,
        ).decode("utf-8", errors="replace").strip()
    except Exception:
        return ""


def git_commit_count(file_path: str | None = None) -> int:
    args = ["rev-list", "--count", "HEAD"]
    if file_path:
        args += ["--", file_path]
    out = git_output(args)
    return int(out) if out.isdigit() else 0


def collect_git_telemetry() -> dict[str, Any]:
    """Collect neutral git timing and co-author trailer telemetry."""
    raw_ts = git_output(["log", "--reverse", "--format=%ct"])
    timestamps = [int(line) for line in raw_ts.splitlines() if line.strip().isdigit()]
    student_ts = timestamps[1:] if len(timestamps) > 1 else []

    if len(student_ts) >= 2:
        commit_span_sec = student_ts[-1] - student_ts[0]
        gaps = [b - a for a, b in zip(student_ts, student_ts[1:])]
        min_commit_gap_sec = min(gaps)
    else:
        commit_span_sec = 0
        min_commit_gap_sec = 0

    raw_msgs = git_output(["log", "--format=%B"])
    ai_trailers = bool(AI_TRAILER_RE.search(raw_msgs))
    return {
        "commit_span_sec": commit_span_sec,
        "min_commit_gap_sec": min_commit_gap_sec,
        "ai_trailers": ai_trailers,
    }


_PRESERVED_NAMES = {
    "sum_divisible_in_range",
    "find_balance_point",
    "has_schedule_conflict",
    "len",
    "range",
    "sorted",
    "sum",
    "min",
    "max",
    "abs",
    "enumerate",
    "zip",
    "int",
    "float",
    "bool",
    "list",
    "tuple",
    "set",
    "dict",
    "True",
    "False",
    "None",
}


class _ASTNormalizer(ast.NodeTransformer):
    def __init__(self) -> None:
        self._map: dict[str, str] = {}

    def _alias(self, name: str) -> str:
        if name in _PRESERVED_NAMES:
            return name
        if name not in self._map:
            self._map[name] = f"v{len(self._map)}"
        return self._map[name]

    def _strip_docstring(self, body: list[ast.stmt]) -> list[ast.stmt]:
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            return body[1:]
        return body

    def visit_Module(self, node: ast.Module) -> ast.AST:
        node.body = [
            stmt for stmt in self._strip_docstring(node.body)
            if not isinstance(stmt, (ast.Import, ast.ImportFrom))
        ]
        self.generic_visit(node)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        prev_map = self._map
        self._map = {}
        node.body = self._strip_docstring(node.body)
        node.returns = None
        self.generic_visit(node)
        self._map = prev_map
        return node

    def visit_arg(self, node: ast.arg) -> ast.AST:
        node.arg = self._alias(node.arg)
        node.annotation = None
        return node

    def visit_Name(self, node: ast.Name) -> ast.AST:
        node.id = self._alias(node.id)
        return node


def compute_ast_hash(file_path: Path) -> str:
    """Return a 16-char SHA-256 hash of the variable-normalized AST."""
    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        normalized = _ASTNormalizer().visit(tree)
        dumped = ast.dump(normalized, include_attributes=False)
        return hashlib.sha256(dumped.encode("utf-8")).hexdigest()[:16]
    except Exception:
        return "PARSE_ERROR"


# ------------------------------------------------------------------------------
# Reference Brute-Force Oracles (for small randomized correctness checks)
# ------------------------------------------------------------------------------


def _ref_sum_divisible(low: int, high: int, k: int) -> int:
    if low > high:
        return 0
    return sum(x for x in range(low, high + 1) if x % k == 0)


def _ref_balance_point(weights: list[int]) -> int:
    for i in range(len(weights)):
        if sum(weights[:i]) == sum(weights[i + 1 :]):
            return i
    return -1


def _ref_schedule_conflict(slots: list[tuple[int, int]]) -> bool:
    n = len(slots)
    for i in range(n):
        s1, e1 = slots[i]
        for j in range(i + 1, n):
            s2, e2 = slots[j]
            if s1 < e2 and s2 < e1:
                return True
    return False


# ------------------------------------------------------------------------------
# Main Grading Pipeline
# ------------------------------------------------------------------------------


def main() -> None:
    results: list[tuple[str, int, int, str]] = []
    breakdown = {
        "student_info": 0,
        "theory": 0,
        "problem_1": 0,
        "problem_2": 0,
        "problem_3": 0,
        "git_audit": 0,
    }

    # 1. Check student.json (1 pt)
    student_id = "UNKNOWN"
    full_name = "UNKNOWN"
    student_valid = False
    try:
        data = json.loads((ROOT / "student.json").read_text(encoding="utf-8"))
        student_id = str(data.get("student_id", "")).strip()
        full_name = str(data.get("full_name", "")).strip()
        if (
            student_id
            and "REPLACE" not in student_id
            and full_name
            and "REPLACE" not in full_name
        ):
            student_valid = True
            breakdown["student_info"] = 1
            results.append(("Student Info (`student.json`)", 1, 1, "Pass"))
        else:
            results.append(("Student Info (`student.json`)", 0, 1, "Placeholder not updated"))
    except Exception as exc:
        results.append(("Student Info (`student.json`)", 0, 1, f"Invalid JSON: {exc}"))

    # 2. Safe import & check theory.py (2 pts: 1 pt snippets + 1 pt witnesses)
    theory_mod = None
    theory_import_err = ""
    try:
        theory_mod = importlib.import_module("theory")
    except Exception as exc:
        theory_import_err = f"{type(exc).__name__}: {exc}"

    if theory_mod is None:
        results.append(("Theory: Code Snippets (`theory.py`)", 0, 1, f"Import error: {theory_import_err}"))
        results.append(("Theory: Asymptotic Proofs (`theory.py`)", 0, 1, f"Import error: {theory_import_err}"))
    else:
        # 2A: Snippet Big-O Classification (1 pt)
        try:
            ans, _ = run_with_timeout(theory_mod.snippet_complexities, 2.0)
            if not isinstance(ans, dict):
                raise TypeError("snippet_complexities() must return a dict")
            wrong = [
                k for k, expected in EXPECTED_SNIPPETS.items()
                if normalize_bigo(ans.get(k)) != expected
            ]
            if not wrong:
                breakdown["theory"] += 1
                results.append(("Theory: Code Snippets (`theory.py`)", 1, 1, "Pass (5/5 correct)"))
            else:
                results.append((
                    "Theory: Code Snippets (`theory.py`)",
                    0,
                    1,
                    f"Incorrect: {', '.join(wrong)} ({5 - len(wrong)}/5 correct)",
                ))
        except Exception as exc:
            results.append(("Theory: Code Snippets (`theory.py`)", 0, 1, f"Error: {type(exc).__name__}: {exc}"))

        # 2B: Personalized Asymptotic Witnesses (1 pt)
        if not student_valid:
            results.append(("Theory: Asymptotic Proofs (`theory.py`)", 0, 1, "Update student.json first"))
        else:
            try:
                p = get_student_params(student_id)
                w_o, _ = run_with_timeout(theory_mod.big_o_witness, 2.0)
                w_om, _ = run_with_timeout(theory_mod.big_omega_witness, 2.0)
                w_th, _ = run_with_timeout(theory_mod.big_theta_witness, 2.0)

                ok_o, msg_o = verify_big_o(w_o, p["a1"], p["b1"], p["d1"])
                ok_om, msg_om = verify_big_omega(w_om, p["a2"], p["b2"])
                ok_th, msg_th = verify_big_theta(w_th, p["a3"], p["b3"], p["d3"])

                failures = []
                if not ok_o:
                    failures.append(f"Big-O ({msg_o})")
                if not ok_om:
                    failures.append(f"Big-Omega ({msg_om})")
                if not ok_th:
                    failures.append(f"Big-Theta ({msg_th})")

                if not failures:
                    breakdown["theory"] += 1
                    results.append(("Theory: Asymptotic Proofs (`theory.py`)", 1, 1, "Pass (3/3 verified)"))
                else:
                    results.append((
                        "Theory: Asymptotic Proofs (`theory.py`)",
                        0,
                        1,
                        "Failed: " + "; ".join(failures),
                    ))
            except Exception as exc:
                results.append(("Theory: Asymptotic Proofs (`theory.py`)", 0, 1, f"Error: {type(exc).__name__}: {exc}"))

    # 3. Safe import algorithms.py
    algo_mod = None
    algo_import_err = ""
    try:
        algo_mod = importlib.import_module("algorithms")
    except Exception as exc:
        algo_import_err = f"{type(exc).__name__}: {exc}"

    if algo_mod is None:
        for label in [
            "P1: `sum_divisible_in_range` Correctness",
            "P1: `sum_divisible_in_range` O(1) Speed",
            "P2: `find_balance_point` Correctness",
            "P2: `find_balance_point` O(n) Speed",
            "P3: `has_schedule_conflict` Correctness",
            "P3: `has_schedule_conflict` O(n log n) Speed",
        ]:
            results.append((label, 0, 1, f"Import error: {algo_import_err}"))
    else:
        rng = random.Random(20260103)

        # ---- Problem 1: sum_divisible_in_range (2 pts) ----
        p1_correct = False
        try:
            def _test_p1_correct() -> None:
                fixed = [
                    (1, 10, 3, 18),
                    (10, 1, 3, 0),
                    (5, 5, 5, 5),
                    (5, 5, 3, 0),
                    (1, 100, 1, 5050),
                    (-10, 10, 3, 0),
                    (-7, -1, 3, -9),
                    (-12, -12, 4, -12),
                    (0, 0, 7, 0),
                    (1, 2, 5, 0),
                ]
                for lo, hi, k, exp in fixed:
                    got = algo_mod.sum_divisible_in_range(lo, hi, k)
                    assert got == exp, f"input=({lo}, {hi}, {k}): expected {exp}, got {got}"
                for _ in range(40):
                    lo = rng.randint(-200, 200)
                    hi = lo + rng.randint(-5, 250)
                    k = rng.randint(1, 25)
                    exp = _ref_sum_divisible(lo, hi, k)
                    got = algo_mod.sum_divisible_in_range(lo, hi, k)
                    assert got == exp, f"input=({lo}, {hi}, {k}): expected {exp}, got {got}"

            run_with_timeout(_test_p1_correct, 2.0)
            p1_correct = True
            breakdown["problem_1"] += 1
            results.append(("P1: `sum_divisible_in_range` Correctness", 1, 1, "Pass"))
        except Exception as exc:
            results.append(("P1: `sum_divisible_in_range` Correctness", 0, 1, f"{type(exc).__name__}: {exc}"))

        if not p1_correct:
            results.append(("P1: `sum_divisible_in_range` O(1) Speed", 0, 1, "Skipped (correctness failed)"))
        else:
            try:
                def _test_p1_perf() -> None:
                    # Large 10^12-scale ranges that require O(1) math
                    cases = [
                        (1, 10**12, 7),
                        (-10**12, 10**12, 13),
                        (1, 10**12, 1),
                        (10**11 + 3, 10**12 - 5, 17),
                    ]
                    for lo, hi, k in cases:
                        first = ((lo + k - 1) // k) * k
                        last = (hi // k) * k
                        exp = 0 if first > last else ((last - first) // k + 1) * (first + last) // 2
                        got = algo_mod.sum_divisible_in_range(lo, hi, k)
                        assert got == exp, f"large range ({lo}, {hi}, {k}) mismatch"

                _, elapsed = run_with_timeout(_test_p1_perf, 1.0)
                if elapsed <= 0.5:
                    breakdown["problem_1"] += 1
                    results.append(("P1: `sum_divisible_in_range` O(1) Speed", 1, 1, f"Pass ({elapsed * 1000:.2f} ms)"))
                else:
                    results.append(("P1: `sum_divisible_in_range` O(1) Speed", 0, 1, f"Too slow ({elapsed:.2f}s > 0.50s)"))
            except Exception as exc:
                results.append(("P1: `sum_divisible_in_range` O(1) Speed", 0, 1, f"{type(exc).__name__}: {exc}"))

        # ---- Problem 2: find_balance_point (2 pts) ----
        p2_correct = False
        try:
            def _test_p2_correct() -> None:
                fixed = [
                    ([], -1),
                    ([42], 0),
                    ([1, 7, 3, 6, 5, 6], 3),
                    ([5, 3, -3], 0),
                    ([2, -2, 9], 2),
                    ([0, 0, 0], 0),
                    ([1, 2, 3], -1),
                    ([-1, -1, -1, -1, -1, 0], 2),
                    ([10, -5, -5, 7, 0], 3),
                ]
                for arr, exp in fixed:
                    got = algo_mod.find_balance_point(list(arr))
                    assert got == exp, f"input={arr}: expected {exp}, got {got}"
                for _ in range(40):
                    n = rng.randint(0, 60)
                    arr = [rng.randint(-10, 10) for _ in range(n)]
                    exp = _ref_balance_point(arr)
                    got = algo_mod.find_balance_point(list(arr))
                    assert got == exp, f"random test failed: expected {exp}, got {got}"

            run_with_timeout(_test_p2_correct, 2.0)
            p2_correct = True
            breakdown["problem_2"] += 1
            results.append(("P2: `find_balance_point` Correctness", 1, 1, "Pass"))
        except Exception as exc:
            results.append(("P2: `find_balance_point` Correctness", 0, 1, f"{type(exc).__name__}: {exc}"))

        if not p2_correct:
            results.append(("P2: `find_balance_point` O(n) Speed", 0, 1, "Skipped (correctness failed)"))
        else:
            try:
                # Worst-case inputs: balance at last index, and no balance point
                n_large = 80_000
                arr_end = [1, -1] * (n_large // 2 - 1) + [1, -1, 99]
                arr_none = [1] * n_large

                def _test_p2_perf() -> None:
                    assert algo_mod.find_balance_point(arr_end) == len(arr_end) - 1
                    assert algo_mod.find_balance_point(arr_none) == -1

                _, elapsed = run_with_timeout(_test_p2_perf, 1.5)
                if elapsed <= 0.8:
                    breakdown["problem_2"] += 1
                    results.append(("P2: `find_balance_point` O(n) Speed", 1, 1, f"Pass ({elapsed * 1000:.1f} ms)"))
                else:
                    results.append(("P2: `find_balance_point` O(n) Speed", 0, 1, f"Too slow ({elapsed:.2f}s > 0.80s)"))
            except Exception as exc:
                results.append(("P2: `find_balance_point` O(n) Speed", 0, 1, f"{type(exc).__name__}: {exc}"))

        # ---- Problem 3: has_schedule_conflict (2 pts) ----
        p3_correct = False
        try:
            def _test_p3_correct() -> None:
                fixed = [
                    ([], False),
                    ([(1, 5)], False),
                    ([(1, 3), (3, 5), (5, 8)], False),
                    ([(5, 8), (1, 3), (3, 5)], False),
                    ([(1, 4), (3, 6)], True),
                    ([(1, 10), (3, 5)], True),
                    ([(2, 4), (2, 4)], True),
                    ([(-10, -5), (-5, 0), (0, 5)], False),
                    ([(-10, -4), (-5, 0)], True),
                    ([(10, 20), (1, 5), (5, 10), (19, 25)], True),
                ]
                for slots, exp in fixed:
                    got = algo_mod.has_schedule_conflict(list(slots))
                    assert got is exp, f"input={slots}: expected {exp}, got {got}"
                for _ in range(40):
                    n = rng.randint(0, 35)
                    slots = []
                    for _ in range(n):
                        s = rng.randint(-100, 100)
                        e = s + rng.randint(1, 20)
                        slots.append((s, e))
                    exp = _ref_schedule_conflict(slots)
                    got = algo_mod.has_schedule_conflict(list(slots))
                    assert got is exp, f"random test failed: expected {exp}, got {got}"

            run_with_timeout(_test_p3_correct, 2.0)
            p3_correct = True
            breakdown["problem_3"] += 1
            results.append(("P3: `has_schedule_conflict` Correctness", 1, 1, "Pass"))
        except Exception as exc:
            results.append(("P3: `has_schedule_conflict` Correctness", 0, 1, f"{type(exc).__name__}: {exc}"))

        if not p3_correct:
            results.append(("P3: `has_schedule_conflict` O(n log n) Speed", 0, 1, "Skipped (correctness failed)"))
        else:
            try:
                n_slots = 40_000
                no_conflict = [(i * 10, i * 10 + 10) for i in range(n_slots)]
                rng.shuffle(no_conflict)

                with_conflict = list(no_conflict)
                with_conflict.append((n_slots * 10 - 1, n_slots * 10 + 5))
                rng.shuffle(with_conflict)

                def _test_p3_perf() -> None:
                    assert algo_mod.has_schedule_conflict(no_conflict) is False
                    assert algo_mod.has_schedule_conflict(with_conflict) is True

                _, elapsed = run_with_timeout(_test_p3_perf, 2.0)
                if elapsed <= 1.0:
                    breakdown["problem_3"] += 1
                    results.append(("P3: `has_schedule_conflict` O(n log n) Speed", 1, 1, f"Pass ({elapsed * 1000:.1f} ms)"))
                else:
                    results.append(("P3: `has_schedule_conflict` O(n log n) Speed", 0, 1, f"Too slow ({elapsed:.2f}s > 1.00s)"))
            except Exception as exc:
                results.append(("P3: `has_schedule_conflict` O(n log n) Speed", 0, 1, f"{type(exc).__name__}: {exc}"))

    # 4. Incremental Commits Audit (1 pt)
    # Expects 1 initial + >= 5 student commits:
    #   - total commits >= 6
    #   - student.json >= 2 (1 initial + >= 1 edit)
    #   - theory.py >= 2 (1 initial + >= 1 edit)
    #   - algorithms.py >= 4 (1 initial + >= 3 edits, one per problem)
    commit_count = git_commit_count()
    student_json_commits = git_commit_count("student.json")
    theory_commits = git_commit_count("theory.py")
    algo_commits = git_commit_count("algorithms.py")

    if (
        commit_count >= 6
        and student_json_commits >= 2
        and theory_commits >= 2
        and algo_commits >= 4
    ):
        breakdown["git_audit"] = 1
        results.append((
            "Incremental Commits Audit",
            1,
            1,
            f"Pass ({commit_count} total; theory.py: {theory_commits - 1}, algorithms.py: {algo_commits - 1} edits)",
        ))
    else:
        reasons = []
        if commit_count < 6:
            reasons.append(f"total={commit_count} (need >=6)")
        if student_json_commits < 2:
            reasons.append("student.json not edited")
        if theory_commits < 2:
            reasons.append("theory.py not edited")
        if algo_commits < 4:
            reasons.append(f"algorithms.py edits={max(0, algo_commits - 1)} (need >=3)")
        results.append(("Incremental Commits Audit", 0, 1, "Failed: " + ", ".join(reasons)))

    total_score = sum(breakdown.values())

    # Build Markdown Scorecard for GitHub Actions Summary
    lines = [
        "## Algorithms and Data Structures — Assignment 1 Scorecard",
        f"**Student:** `{student_id}` — {full_name}",
        "",
        "| Rubric Item | Score | Status |",
        "| :--- | :---: | :--- |",
    ]
    for name, pts, max_pts, status in results:
        lines.append(f"| {name} | {pts} / {max_pts} | {status} |")
    lines.append(f"| **Total** | **{total_score} / 10** | |")

    (ROOT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Collect Neutral Telemetry + Build Webhook Payload
    telemetry = collect_git_telemetry()
    ast_hash = compute_ast_hash(ROOT / "algorithms.py")

    payload = {
        "assignment": "assignment-1",
        "student_id": student_id,
        "full_name": full_name,
        "github_user": os.environ.get("GITHUB_ACTOR", "unknown"),
        "repo_url": f"https://github.com/{os.environ.get('GITHUB_REPOSITORY', '')}",
        "commits": commit_count,
        "score": total_score,
        "breakdown": breakdown,
        "commit_span_sec": telemetry["commit_span_sec"],
        "min_commit_gap_sec": telemetry["min_commit_gap_sec"],
        "ai_trailers": telemetry["ai_trailers"],
        "ast_hash": ast_hash,
        "integrity_hash": os.environ.get("INTEGRITY_HASH", ""),
    }
    (ROOT / "payload.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    if total_score < 10:
        sys.exit(1)


if __name__ == "__main__":
    main()
