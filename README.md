# Algorithms and Data Structures
## Assignment 1: Algorithm Analysis & Optimization

## Objectives
1. Analyze the time complexity of loops and code structures using **primitive operation counting** and the **7 fundamental growth functions**.
2. Construct formal witnesses $(c, n_0)$ and $(c_1, c_2, n_0)$ for **$O, \Omega, \Theta$** bounds.
3. Optimize naive algorithms from $O(n) \to O(1)$, $O(n^2) \to O(n)$, and $O(n^2) \to O(n \log n)$ and verify performance on large inputs.
4. Maintain clean **incremental Git commits** (at least 5 new commits, one per milestone).

---

## Grading Rubric (10 Points)

| Milestone | File | Task | Points |
| :--- | :--- | :--- | :---: |
| Commit 1 | `student.json` | Update with your Student ID and Full Name | 1 |
| Commit 2 | `theory.py` | Complete `snippet_complexities()` (1 pt) and personalized proofs (1 pt) | 2 |
| Commit 3 | `algorithms.py` | Implement `sum_divisible_in_range()` in $O(1)$ *(1 pt correctness + 1 pt speed)* | 2 |
| Commit 4 | `algorithms.py` | Implement `find_balance_point()` in $O(n)$ *(1 pt correctness + 1 pt speed)* | 2 |
| Commit 5 | `algorithms.py` | Implement `has_schedule_conflict()` in $O(n \log n)$ *(1 pt correctness + 1 pt speed)* | 2 |
| Git Audit | Git history | At least 5 incremental commits covering all milestones (total $\ge 6$ commits) | 1 |

---

## Task Specifications

### Task 1: Student Info (`student.json`) — 1 Point
Replace the placeholder values with your real Student ID and Full Name:
```json
{
  "student_id": "6601012610001",
  "full_name": "Somchai Jaidee"
}
```
> **Important:** Do this step **first**, because your personalized equations in `theory.py` are generated from your `student_id`.

---

### Task 2: Theory & Asymptotic Proofs (`theory.py`) — 2 Points

#### Part 2A: Code Snippet Big-O Classification (1 Point)
Open `theory.py` and analyze the worst-case time complexity of `snippet_1` through `snippet_5` as a function of `n`. Complete `snippet_complexities()` by mapping each snippet to its **tightest** Big-O class chosen from the 7 fundamental growth functions:

`"O(1)"`, `"O(log n)"`, `"O(n)"`, `"O(n log n)"`, `"O(n^2)"`, `"O(n^3)"`, `"O(2^n)"`

#### Part 2B: Personalized Formal Witnesses (1 Point)
After updating `student.json`, run:
```bash
python theory.py
```
You will see **three personalized equations** generated uniquely for your Student ID, for example:
```text
Personalized Asymptotic Equations for Student ID: 6601012610001
------------------------------------------------------------
1. Big-O:     t_O(n)     = 5n^2 + 20n + 60   in O(n^2)
2. Big-Omega: t_Omega(n) = 6n^3 - 10n^2      in Omega(n^3)
3. Big-Theta: t_Theta(n) = 4n^2 - 8n + 4     in Theta(n^2)
```
Implement the three witness functions in `theory.py` for **your** printed equations:
- **`big_o_witness()`** $\to$ return `(c, n0)` with $c > 0$ and integer $n_0 \ge 0$ such that:
  $$0 \le t_O(n) \le c \cdot n^2 \quad \text{for all integers } n \ge n_0$$
- **`big_omega_witness()`** $\to$ return `(c, n0)` with $c > 0$ and integer $n_0 \ge 0$ such that:
  $$t_\Omega(n) \ge c \cdot n^3 \quad \text{for all integers } n \ge n_0$$
- **`big_theta_witness()`** $\to$ return `(c1, c2, n0)` with $c_1 > 0,\ c_2 > 0$, and integer $n_0 \ge 0$ such that:
  $$c_2 \cdot n^2 \le t_\Theta(n) \le c_1 \cdot n^2 \quad \text{for all integers } n \ge n_0$$
  *(Note the order matches the lecture slides: `c1` is the **upper** constant, `c2` is the **lower** constant.)*

> **Note:** Infinitely many valid witnesses exist. The autograder verifies your inequalities mathematically for all $n \ge n_0$ — do **not** modify `get_student_params()`.

---

### Task 3 (Problem 1): `sum_divisible_in_range(low, high, k)` — 2 Points
**File:** `algorithms.py` | **Target Time Complexity:** $O(1)$

Given integers `low`, `high`, and a positive integer `k` ($k > 0$), return the **sum of all integers** $x$ in the closed range $[\text{low}, \text{high}]$ that are divisible by `k` (i.e., `x % k == 0`).

- Return `0` if `low > high` or if no multiple of `k` lies in `[low, high]`.
- Must work for negative numbers, zero, and very large ranges.

**Examples:**

| Input `(low, high, k)` | Output | Explanation |
| :--- | :---: | :--- |
| `(1, 10, 3)` | `18` | $3 + 6 + 9 = 18$ |
| `(10, 1, 3)` | `0` | Empty range (`low > high`) |
| `(-7, -1, 3)` | `-9` | $(-6) + (-3) = -9$ |
| `(-10, 10, 3)` | `0` | $-9 - 6 - 3 + 0 + 3 + 6 + 9 = 0$ |
| `(5, 5, 3)` | `0` | `5` is not divisible by `3` |

- **Correctness (1 pt):** Fixed edge cases + randomized small ranges.
- **Speed (1 pt):** Ranges up to $10^{12}$ (must finish in $< 0.5\text{ s}$). A loop over `[low, high]` takes $O(\text{high} - \text{low})$ and will time out — derive an $O(1)$ closed-form arithmetic series formula instead.

---

### Task 4 (Problem 2): `find_balance_point(weights)` — 2 Points
**File:** `algorithms.py` | **Target Time Complexity:** $O(n)$

Given a list of integers `weights`, return the **smallest index `i`** ($0 \le i < n$) such that the sum of elements strictly to the left of `i` equals the sum of elements strictly to the right of `i`:

$$\sum_{j=0}^{i-1} \text{weights}[j] = \sum_{j=i+1}^{n-1} \text{weights}[j]$$

- The sum of an empty left side (`i = 0`) or empty right side (`i = n - 1`) is `0`.
- Return `-1` if no balance point exists (including when `weights` is empty `[]`).
- Elements may be negative, zero, or positive.

**Examples:**

| Input `weights` | Output | Explanation |
| :--- | :---: | :--- |
| `[1, 7, 3, 6, 5, 6]` | `3` | Left `1+7+3 = 11`, Right `5+6 = 11` |
| `[5, 3, -3]` | `0` | Left `0`, Right `3 + (-3) = 0` |
| `[0, 0, 0]` | `0` | Indices `0, 1, 2` all balance; return smallest (`0`) |
| `[42]` | `0` | Left `0`, Right `0` |
| `[1, 2, 3]` | `-1` | No index balances left and right sums |

- **Correctness (1 pt):** Edge cases + randomized small lists.
- **Speed (1 pt):** Lists of size $n = 80{,}000$ (must finish in $< 0.8\text{ s}$). Calling `sum(weights[:i])` inside a loop is a hidden $O(n^2)$ trap and will time out — compute the total sum once and track the running left sum in a single $O(n)$ pass.

---

### Task 5 (Problem 3): `has_schedule_conflict(slots)` — 2 Points
**File:** `algorithms.py` | **Target Time Complexity:** $O(n \log n)$

Given a list of half-open time slots `slots`, where each element is a tuple `(start, end)` with `start < end`, return `True` if **any two slots overlap** in time, and `False` otherwise.

- Intervals are half-open $[start, end)$: touching boundaries like `(1, 3)` and `(3, 5)` do **not** overlap.
- Partial overlap, nested intervals, or identical intervals **do** overlap.
- An empty list `[]` or a single slot has no conflict (`False`).
- Input slots are **not** guaranteed to be sorted, and timestamps may be negative.

**Examples:**

| Input `slots` | Output | Explanation |
| :--- | :---: | :--- |
| `[(5, 8), (1, 3), (3, 5)]` | `False` | Sorted: `[1,3), [3,5), [5,8)` — boundaries touch, no overlap |
| `[(1, 4), (3, 6)]` | `True` | Overlap on `[3, 4)` |
| `[(1, 10), (3, 5)]` | `True` | `(3, 5)` lies inside `(1, 10)` |
| `[(2, 4), (2, 4)]` | `True` | Identical intervals overlap |
| `[]` | `False` | No slots |

- **Correctness (1 pt):** Edge cases + randomized small schedules.
- **Speed (1 pt):** Shuffled schedules of size $n = 40{,}000$ (must finish in $< 1.0\text{ s}$). Comparing every pair `(i, j)` is $O(n^2)$ and will time out — sort the intervals first and perform a single linear scan in $O(n \log n)$.

---

## Step-by-Step Git Workflow

1. **Fork** this repository to your own GitHub account.
2. Go to the **Actions** tab in *your forked repository* and click **"I understand my workflows, go ahead and enable them"**.
3. **Clone** your forked repository:
   ```bash
   git clone https://github.com/<your-username>/ads-assignment-1.git
   cd ads-assignment-1
   ```
4. **Milestone 1 (1 pt):** Edit `student.json` with your Student ID and Full Name, then commit:
   ```bash
   git add student.json
   git commit -m "chore: add student info"
   ```
5. **Milestone 2 (2 pts):** Run `python theory.py` to view your personalized equations, complete `theory.py`, then commit:
   ```bash
   git add theory.py
   git commit -m "feat: complete theory and asymptotic proofs"
   ```
6. **Milestone 3 (2 pts):** Implement `sum_divisible_in_range()` in `algorithms.py` ($O(1)$), then commit:
   ```bash
   git add algorithms.py
   git commit -m "feat: implement O(1) sum_divisible_in_range"
   ```
7. **Milestone 4 (2 pts):** Implement `find_balance_point()` in `algorithms.py` ($O(n)$), then commit:
   ```bash
   git add algorithms.py
   git commit -m "feat: implement O(n) find_balance_point"
   ```
8. **Milestone 5 (2 pts):** Implement `has_schedule_conflict()` in `algorithms.py` ($O(n \log n)$), then commit:
   ```bash
   git add algorithms.py
   git commit -m "feat: implement O(n log n) has_schedule_conflict"
   ```
9. **Push & Verify:**
   ```bash
   git push origin main
   ```
   Open the **Actions** tab on GitHub, click the latest workflow run to inspect your **Scorecard**, and confirm a green checkmark (✓).

---

## Local Testing
Run the autograder locally before pushing:
```bash
python tests/grade.py
cat summary.md
```

---

## Academic Integrity Policy
- Write and understand every line of code you submit.
- Do **not** modify `tests/grade.py` or `.github/workflows/autograde.yml` (monitored via integrity hash).
- Submissions include neutral Git/AST telemetry and are subject to **random 1–2 minute oral spot-checks** in class where you may be asked to explain your algorithm and complexity analysis.
