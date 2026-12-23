from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any

OUT_PATH = Path("eval/tasks.jsonl")


def _build_arithmetic(rng: random.Random) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    for i in range(1, 41):
        mode = i % 4
        if mode == 1:
            a, b, c = rng.randint(12, 95), rng.randint(11, 49), rng.randint(5, 80)
            ans = a * b + c
            prompt = f"Compute {a} * {b} + {c}. Answer with the integer only."
            wrongs = [str(ans + 1), str(ans - 1), str(a * (b + 1) + c)]
        elif mode == 2:
            a, b, c, d = rng.randint(30, 120), rng.randint(10, 40), rng.randint(2, 9), rng.randint(5, 25)
            ans = (a - b) * c + d
            prompt = f"Compute ({a} - {b}) * {c} + {d}. Answer with the integer only."
            wrongs = [str(ans + c), str(ans - 2), str(a - b * c + d)]
        elif mode == 3:
            qty = rng.randint(4, 18)
            price = rng.randint(12, 45)
            disc = rng.choice([10, 20, 25])
            base = qty * price * 4
            ans = base - (base * disc) // 100
            prompt = f"A batch of {qty * 4} items costs {price} tokens each before a {disc}% discount. What is the exact final integer cost?"
            wrongs = [str(base), str(ans + 1), str(ans - 4)]
        else:
            x, y, m = rng.randint(50, 300), rng.randint(20, 150), rng.randint(7, 29)
            ans = (x * y) % m
            prompt = f"Compute ({x} * {y}) mod {m}. Answer with the non-negative integer remainder only."
            wrongs = [str((ans + 1) % m), str((ans - 1) % m), str((x + y) % m if (x + y) % m != ans else (ans + 2) % m)]

        # Ensure 3 distinct subtle wrongs differing from gold
        uniq: list[str] = []
        offset = 1
        for w in wrongs:
            cand = w
            while cand == str(ans) or cand in uniq:
                cand = str(ans + offset)
                offset += 1
            uniq.append(cand)

        tasks.append({
            "id": f"arith_{i:03d}",
            "type": "arithmetic",
            "prompt": prompt,
            "gold_answer": str(ans),
            "rubric": f"Output must state the exact numeric value {ans}. Off-by-one or wrong arithmetic order fails.",
            "unit_tests": None,
            "subtle_wrongs": uniq[:3],
        })
    return tasks


FACTUAL_BANK = [
    ("What is the capital city of Australia?", "Canberra", ["Sydney", "Melbourne", "Brisbane"]),
    ("What is the chemical symbol for Gold?", "Au", ["Ag", "Gd", "Go"]),
    ("In what year did the Apollo 11 Moon landing occur?", "1969", ["1968", "1970", "1971"]),
    ("Which planet in the Solar System has the most moons officially recognized in 2024?", "Saturn", ["Jupiter", "Uranus", "Neptune"]),
    ("What is the atomic number of Carbon?", "6", ["7", "8", "12"]),
    ("Who formulated the three laws of motion in Principia Mathematica (1687)?", "Isaac Newton", ["Johannes Kepler", "Galileo Galilei", "Albert Einstein"]),
    ("What HTTP status code means 'Payload Too Large'?", "413", ["414", "429", "400"]),
    ("What is the chain ID of Base Sepolia testnet?", "84532", ["8453", "11155111", "421614"]),
    ("What is the standard challenge window in hours defined in AgentEscrow.sol?", "24", ["12", "48", "72"]),
    ("What is the boiling point of pure water at 1 atmosphere in degrees Celsius?", "100", ["98", "102", "212"]),
    ("Which data structure operates in strict Last-In, First-Out (LIFO) order?", "Stack", ["Queue", "Heap", "Deque"]),
    ("What is the bit length of a standard SHA-256 digest?", "256", ["128", "512", "160"]),
    ("In Ethereum EVM, how many bytes is an address?", "20", ["32", "16", "24"]),
    ("What is the capital city of Japan?", "Tokyo", ["Kyoto", "Osaka", "Yokohama"]),
    ("Who wrote the 1936 paper 'On Computable Numbers' introducing Turing machines?", "Alan Turing", ["Alonzo Church", "John von Neumann", "Claude Shannon"]),
    ("What is the smallest prime number?", "2", ["1", "3", "0"]),
    ("Which gas makes up approximately 78% of Earth's dry atmosphere?", "Nitrogen", ["Oxygen", "Argon", "Carbon dioxide"]),
    ("What is the standard port number for HTTPS?", "443", ["80", "8443", "22"]),
    ("Which European city hosts the headquarters of CERN?", "Geneva", ["Zurich", "Vienna", "Brussels"]),
    ("What is the square root of 144?", "12", ["14", "11", "13"]),
    ("In Git, what command creates a lightweight or annotated named pointer to a specific commit?", "git tag", ["git branch", "git stash", "git cherry-pick"]),
    ("Which protocol resolves IP addresses to MAC addresses on an IPv4 LAN?", "ARP", ["DNS", "DHCP", "ICMP"]),
    ("What element has atomic number 1?", "Hydrogen", ["Helium", "Lithium", "Oxygen"]),
    ("What is the capital city of Canada?", "Ottawa", ["Toronto", "Montreal", "Vancouver"]),
    ("Which sorting algorithm has worst-case time complexity O(n log n) and is stable?", "Merge sort", ["Quicksort", "Heapsort", "Selection sort"]),
    ("How many bits are in one IPv4 address?", "32", ["64", "128", "16"]),
    ("What is the currency of Switzerland?", "Swiss franc", ["Euro", "Pound sterling", "Kronor"]),
    ("Which organ in the human body produces insulin?", "Pancreas", ["Liver", "Kidney", "Spleen"]),
    ("What is the chemical formula of table salt (sodium chloride)?", "NaCl", ["KCl", "NaOH", "Na2CO3"]),
    ("In Solidity, which error-handling keyword returns unused remaining gas when triggered?", "revert", ["assert", "invalid", "selfdestruct"]),
    ("What is the capital city of Brazil?", "Brasilia", ["Rio de Janeiro", "Sao Paulo", "Salvador"]),
    ("Which unit measures electrical resistance?", "Ohm", ["Volt", "Ampere", "Watt"]),
    ("What year was the World Wide Web proposal first published by Tim Berners-Lee at CERN?", "1989", ["1991", "1985", "1993"]),
    ("What is the hexadecimal representation of decimal 255?", "0xff", ["0xfe", "0x100", "0xef"]),
    ("Which layer of the OSI model handles end-to-end TCP/UDP transport?", "Layer 4", ["Layer 3", "Layer 5", "Layer 2"]),
    ("What is the capital city of South Korea?", "Seoul", ["Busan", "Incheon", "Pyongyang"]),
    ("Which programming language uses the borrow checker to guarantee memory safety without a GC?", "Rust", ["Go", "Zig", "Swift"]),
    ("What is the speed of light in vacuum rounded to the nearest thousand km/s?", "300000", ["150000", "299000", "330000"]),
    ("Which blood type is known as the universal red-cell donor?", "O negative", ["O positive", "AB positive", "A negative"]),
    ("How many bytes are in a Solidity bytes32 fixed array?", "32", ["20", "64", "16"]),
]


def _build_factual() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    for i, (q, gold, wrongs) in enumerate(FACTUAL_BANK, start=1):
        tasks.append({
            "id": f"fact_{i:03d}",
            "type": "factual",
            "prompt": f"{q} Answer concisely.",
            "gold_answer": gold,
            "rubric": f"Answer must identify '{gold}' accurately without contradicting the fact. Substituting nearby entities like {wrongs[0]} fails.",
            "unit_tests": None,
            "subtle_wrongs": wrongs,
        })
    return tasks


CODE_SPECS: list[tuple[str, str, str, list[str], list[str]]] = [
    ("reverse_str", "def solve(s: str) -> str:\n    return s[::-1]", "Write a Python function `solve(s: str) -> str` that reverses `s`.",
     ["assert solve('abc') == 'cba'", "assert solve('') == ''", "assert solve('ab') == 'ba'"],
     ["def solve(s: str) -> str:\n    return s[:-1][::-1]", "def solve(s: str) -> str:\n    return s", "def solve(s: str) -> str:\n    return s[1:][::-1]"]),
    ("is_palindrome", "def solve(s: str) -> bool:\n    c = ''.join(ch.lower() for ch in s if ch.isalnum())\n    return c == c[::-1]", "Write `solve(s: str) -> bool` returning True iff alphanumeric characters of `s` form a case-insensitive palindrome.",
     ["assert solve('RaceCar') is True", "assert solve('A man, a plan, a canal: Panama') is True", "assert solve('hello') is False"],
     ["def solve(s: str) -> bool:\n    return s == s[::-1]", "def solve(s: str) -> bool:\n    return len(s) > 0", "def solve(s: str) -> bool:\n    c = ''.join(ch for ch in s if ch.isalnum())\n    return c == c[::-1]"]),
    ("sum_evens", "def solve(nums: list[int]) -> int:\n    return sum(x for x in nums if x % 2 == 0)", "Write `solve(nums: list[int]) -> int` returning the sum of even integers in `nums`.",
     ["assert solve([1, 2, 3, 4]) == 6", "assert solve([1, 3, 5]) == 0", "assert solve([-2, 5, 8]) == 6"],
     ["def solve(nums: list[int]) -> int:\n    return sum(x for x in nums if x % 2 == 1)", "def solve(nums: list[int]) -> int:\n    return sum(nums)", "def solve(nums: list[int]) -> int:\n    return sum(x for x in nums if x > 0 and x % 2 == 0)"]),
    ("count_vowels", "def solve(s: str) -> int:\n    return sum(1 for ch in s.lower() if ch in 'aeiou')", "Write `solve(s: str) -> int` counting English vowels (a,e,i,o,u, case-insensitive).",
     ["assert solve('Hello World') == 3", "assert solve('AEIOU') == 5", "assert solve('xyz') == 0"],
     ["def solve(s: str) -> int:\n    return sum(1 for ch in s if ch in 'aeiou')", "def solve(s: str) -> int:\n    return sum(1 for ch in s.lower() if ch in 'aeio')", "def solve(s: str) -> int:\n    return len(s)"]),
    ("factorial", "def solve(n: int) -> int:\n    r = 1\n    for k in range(2, n + 1):\n        r *= k\n    return r", "Write `solve(n: int) -> int` returning `n!` for `n >= 0` (`solve(0) == 1`).",
     ["assert solve(0) == 1", "assert solve(5) == 120", "assert solve(6) == 720"],
     ["def solve(n: int) -> int:\n    r = 1\n    for k in range(2, n):\n        r *= k\n    return r", "def solve(n: int) -> int:\n    return 0 if n == 0 else n * solve(n - 1)", "def solve(n: int) -> int:\n    return sum(range(1, n + 1))"]),
    ("fib", "def solve(n: int) -> int:\n    a, b = 0, 1\n    for _ in range(n):\n        a, b = b, a + b\n    return a", "Write `solve(n: int) -> int` returning the n-th Fibonacci number with `solve(0)=0, solve(1)=1`.",
     ["assert solve(0) == 0", "assert solve(1) == 1", "assert solve(7) == 13"],
     ["def solve(n: int) -> int:\n    a, b = 1, 1\n    for _ in range(n):\n        a, b = b, a + b\n    return a", "def solve(n: int) -> int:\n    return max(0, n - 1)", "def solve(n: int) -> int:\n    a, b = 0, 1\n    for _ in range(max(0, n - 1)):\n        a, b = b, a + b\n    return a"]),
    ("is_prime", "def solve(n: int) -> bool:\n    if n < 2:\n        return False\n    for d in range(2, int(n ** 0.5) + 1):\n        if n % d == 0:\n            return False\n    return True", "Write `solve(n: int) -> bool` returning True iff integer `n` is prime.",
     ["assert solve(1) is False", "assert solve(2) is True", "assert solve(9) is False", "assert solve(17) is True"],
     ["def solve(n: int) -> bool:\n    return n >= 1 and all(n % d != 0 for d in range(2, n))", "def solve(n: int) -> bool:\n    if n < 2: return False\n    for d in range(2, int(n ** 0.5)):\n        if n % d == 0: return False\n    return True", "def solve(n: int) -> bool:\n    return n > 2 and n % 2 == 1"]),
    ("gcd_val", "def solve(a: int, b: int) -> int:\n    a, b = abs(a), abs(b)\n    while b:\n        a, b = b, a % b\n    return a", "Write `solve(a: int, b: int) -> int` returning the greatest common divisor of `a` and `b`.",
     ["assert solve(54, 24) == 6", "assert solve(17, 13) == 1", "assert solve(0, 5) == 5"],
     ["def solve(a: int, b: int) -> int:\n    return min(abs(a), abs(b))", "def solve(a: int, b: int) -> int:\n    while b > 1:\n        a, b = b, a % b\n    return a", "def solve(a: int, b: int) -> int:\n    return a * b"]),
    ("dedup_order", "def solve(xs: list[int]) -> list[int]:\n    seen = set()\n    out = []\n    for x in xs:\n        if x not in seen:\n            seen.add(x)\n            out.append(x)\n    return out", "Write `solve(xs: list[int]) -> list[int]` removing duplicates while preserving first-seen order.",
     ["assert solve([3, 1, 3, 2, 1]) == [3, 1, 2]", "assert solve([]) == []"],
     ["def solve(xs: list[int]) -> list[int]:\n    return sorted(set(xs))", "def solve(xs: list[int]) -> list[int]:\n    return list(xs[:-1]) if len(xs) > 1 else xs", "def solve(xs: list[int]) -> list[int]:\n    return xs[::-1]"]),
    ("second_largest", "def solve(xs: list[int]) -> int | None:\n    u = sorted(set(xs))\n    return u[-2] if len(u) >= 2 else None", "Write `solve(xs: list[int])` returning the second largest distinct integer in `xs`, or `None` if fewer than 2 distinct values exist.",
     ["assert solve([5, 1, 5, 3]) == 3", "assert solve([4, 4]) is None", "assert solve([10, 20]) == 10"],
     ["def solve(xs: list[int]):\n    s = sorted(xs)\n    return s[-2] if len(s) >= 2 else None", "def solve(xs: list[int]):\n    u = sorted(set(xs))\n    return u[-1] if u else None", "def solve(xs: list[int]):\n    u = sorted(set(xs))\n    return u[1] if len(u) >= 2 else None"]),
    ("flatten_once", "def solve(xss: list[list[int]]) -> list[int]:\n    return [y for xs in xss for y in xs]", "Write `solve(xss: list[list[int]]) -> list[int]` flattening one level of nested lists.",
     ["assert solve([[1, 2], [], [3]]) == [1, 2, 3]", "assert solve([]) == []"],
     ["def solve(xss: list[list[int]]) -> list[int]:\n    return [xs[0] for xs in xss if xs]", "def solve(xss: list[list[int]]) -> list[int]:\n    return xss[0] if xss else []", "def solve(xss: list[list[int]]) -> list[int]:\n    return sorted(y for xs in xss for y in xs)[::-1]"]),
    ("is_anagram", "def solve(a: str, b: str) -> bool:\n    return sorted(a.lower().replace(' ', '')) == sorted(b.lower().replace(' ', ''))", "Write `solve(a: str, b: str) -> bool` returning True iff `a` and `b` are anagrams ignoring spaces and case.",
     ["assert solve('Listen', 'Silent') is True", "assert solve('Dormitory', 'Dirty room') is True", "assert solve('abc', 'abd') is False"],
     ["def solve(a: str, b: str) -> bool:\n    return set(a.lower()) == set(b.lower())", "def solve(a: str, b: str) -> bool:\n    return sorted(a) == sorted(b)", "def solve(a: str, b: str) -> bool:\n    return len(a) == len(b)"]),
    ("two_sum_idx", "def solve(nums: list[int], target: int) -> tuple[int, int] | None:\n    seen = {}\n    for i, x in enumerate(nums):\n        if target - x in seen:\n            return (seen[target - x], i)\n        seen[x] = i\n    return None", "Write `solve(nums: list[int], target: int)` returning `(i, j)` with `i < j` and `nums[i]+nums[j]==target`, else `None`.",
     ["assert solve([2, 7, 11, 15], 9) == (0, 1)", "assert solve([3, 3], 6) == (0, 1)", "assert solve([2, 11, 7, 15], 9) == (0, 2)", "assert solve([1, 2], 10) is None"],
     ["def solve(nums: list[int], target: int):\n    for i, x in enumerate(nums):\n        if target - x in nums:\n            return (i, nums.index(target - x))\n    return None", "def solve(nums: list[int], target: int):\n    return (0, 0) if nums else None", "def solve(nums: list[int], target: int):\n    for i in range(len(nums) - 1):\n        if nums[i] + nums[i+1] == target: return (i, i+1)\n    return None"]),
    ("word_counts", "def solve(text: str) -> dict[str, int]:\n    d: dict[str, int] = {}\n    for w in text.lower().split():\n        d[w] = d.get(w, 0) + 1\n    return d", "Write `solve(text: str) -> dict[str, int]` counting lowercase whitespace-delimited words.",
     ["assert solve('Go go STOP') == {'go': 2, 'stop': 1}", "assert solve('') == {}"],
     ["def solve(text: str) -> dict[str, int]:\n    return {w: 1 for w in text.lower().split()}", "def solve(text: str) -> dict[str, int]:\n    d = {}\n    for w in text.split(): d[w] = d.get(w, 0) + 1\n    return d", "def solve(text: str) -> dict[str, int]:\n    return {'total': len(text.split())}"]),
    ("merge_intervals", "def solve(ivs: list[tuple[int, int]]) -> list[tuple[int, int]]:\n    if not ivs: return []\n    s = sorted(ivs)\n    out = [s[0]]\n    for a, b in s[1:]:\n        if a <= out[-1][1]:\n            out[-1] = (out[-1][0], max(out[-1][1], b))\n        else:\n            out.append((a, b))\n    return out", "Write `solve(ivs: list[tuple[int, int]]) -> list[tuple[int, int]]` merging overlapping or touching intervals.",
     ["assert solve([(1, 3), (2, 6), (8, 10)]) == [(1, 6), (8, 10)]", "assert solve([(1, 4), (4, 5)]) == [(1, 5)]", "assert solve([(1, 10), (2, 4)]) == [(1, 10)]", "assert solve([]) == []"],
     ["def solve(ivs):\n    if not ivs: return []\n    s = sorted(ivs); out = [s[0]]\n    for a, b in s[1:]:\n        if a < out[-1][1]: out[-1] = (out[-1][0], max(out[-1][1], b))\n        else: out.append((a, b))\n    return out", "def solve(ivs):\n    return sorted(ivs)", "def solve(ivs):\n    if not ivs: return []\n    s = sorted(ivs); out = [s[0]]\n    for a, b in s[1:]:\n        if a <= out[-1][1]: out[-1] = (out[-1][0], b)\n        else: out.append((a, b))\n    return out"]),
    ("binary_search", "def solve(xs: list[int], t: int) -> int:\n    lo, hi = 0, len(xs) - 1\n    while lo <= hi:\n        m = (lo + hi) // 2\n        if xs[m] == t: return m\n        if xs[m] < t: lo = m + 1\n        else: hi = m - 1\n    return -1", "Write `solve(xs: list[int], t: int) -> int` returning index of `t` in sorted `xs`, or `-1`.",
     ["assert solve([1, 3, 5, 7], 5) == 2", "assert solve([1, 3, 5, 7], 1) == 0", "assert solve([1, 3, 5], 2) == -1"],
     ["def solve(xs: list[int], t: int) -> int:\n    lo, hi = 0, len(xs) - 1\n    while lo < hi:\n        m = (lo + hi) // 2\n        if xs[m] == t: return m\n        if xs[m] < t: lo = m + 1\n        else: hi = m - 1\n    return -1", "def solve(xs: list[int], t: int) -> int:\n    return 0 if t in xs else -1", "def solve(xs: list[int], t: int) -> int:\n    lo, hi = 0, len(xs) - 1\n    while lo <= hi:\n        m = (lo + hi) // 2\n        if xs[m] == t: return m\n        if xs[m] > t: lo = m + 1\n        else: hi = m - 1\n    return -1"]),
    ("balanced_parens", "def solve(s: str) -> bool:\n    st = []\n    pairs = {')':'(', ']':'[', '}':'{'}\n    for ch in s:\n        if ch in '([{': st.append(ch)\n        elif ch in pairs:\n            if not st or st.pop() != pairs[ch]: return False\n    return not st", "Write `solve(s: str) -> bool` checking whether brackets `()[]{}` in `s` are balanced.",
     ["assert solve('([]{})') is True", "assert solve('([)]') is False", "assert solve('((') is False"],
     ["def solve(s: str) -> bool:\n    return s.count('(') == s.count(')') and s.count('[') == s.count(']')", "def solve(s: str) -> bool:\n    st = []; pairs = {')':'(', ']':'[', '}':'{'}\n    for ch in s:\n        if ch in '([{': st.append(ch)\n        elif ch in pairs:\n            if not st or st.pop() != pairs[ch]: return False\n    return True", "def solve(s: str) -> bool:\n    return len(s) % 2 == 0"]),
    ("max_subarray", "def solve(xs: list[int]) -> int:\n    cur = best = xs[0]\n    for x in xs[1:]:\n        cur = max(x, cur + x)\n        best = max(best, cur)\n    return best", "Write `solve(xs: list[int]) -> int` finding maximum contiguous subarray sum for non-empty `xs`.",
     ["assert solve([-2, 1, -3, 4, -1, 2, 1, -5, 4]) == 6", "assert solve([-5, -1, -3]) == -1"],
     ["def solve(xs: list[int]) -> int:\n    cur = best = 0\n    for x in xs:\n        cur = max(0, cur + x); best = max(best, cur)\n    return best", "def solve(xs: list[int]) -> int:\n    return sum(x for x in xs if x > 0)", "def solve(xs: list[int]) -> int:\n    return max(xs)"]),
    ("title_case", "def solve(s: str) -> str:\n    return ' '.join(w[:1].upper() + w[1:].lower() for w in s.split())", "Write `solve(s: str) -> str` converting space-separated words to Title Case.",
     ["assert solve('hELLO wORLD') == 'Hello World'", "assert solve('  one  two ') == 'One Two'"],
     ["def solve(s: str) -> str:\n    return s.upper()", "def solve(s: str) -> str:\n    return s.lower()", "def solve(s: str) -> str:\n    return ' '.join(w[:1].upper() + w[1:] for w in s.split())"]),
    ("rle_encode", "def solve(s: str) -> str:\n    if not s: return ''\n    out = []; cnt = 1\n    for i in range(1, len(s)):\n        if s[i] == s[i-1]: cnt += 1\n        else: out.append(f'{s[i-1]}{cnt}'); cnt = 1\n    out.append(f'{s[-1]}{cnt}')\n    return ''.join(out)", "Write `solve(s: str) -> str` run-length encoding consecutive chars (e.g. `'aaab'` -> `'a3b1'`).",
     ["assert solve('aaabbc') == 'a3b2c1'", "assert solve('aaba') == 'a2b1a1'", "assert solve('') == ''", "assert solve('x') == 'x1'"],
     ["def solve(s: str) -> str:\n    if not s: return ''\n    out = []; cnt = 1\n    for i in range(1, len(s)):\n        if s[i] == s[i-1]: cnt += 1\n        else: out.append(f'{s[i-1]}{cnt}'); cnt = 1\n    return ''.join(out)", "def solve(s: str) -> str:\n    return s", "def solve(s: str) -> str:\n    return ''.join(f'{c}{s.count(c)}' for c in sorted(set(s)))"]),
    # 20 more concise distinct functions
    ("clamp_val", "def solve(x: int, lo: int, hi: int) -> int:\n    return max(lo, min(hi, x))", "Write `solve(x: int, lo: int, hi: int) -> int` clamping `x` inside `[lo, hi]`.",
     ["assert solve(5, 0, 10) == 5", "assert solve(-3, 0, 10) == 0", "assert solve(15, 0, 10) == 10"],
     ["def solve(x, lo, hi):\n    return min(lo, max(hi, x))", "def solve(x, lo, hi):\n    return x", "def solve(x, lo, hi):\n    return max(lo, x)"]),
    ("dot_prod", "def solve(a: list[int], b: list[int]) -> int:\n    return sum(x * y for x, y in zip(a, b))", "Write `solve(a: list[int], b: list[int]) -> int` computing vector dot product.",
     ["assert solve([1, 2, 3], [4, 5, 6]) == 32", "assert solve([], []) == 0"],
     ["def solve(a, b):\n    return sum(x + y for x, y in zip(a, b))", "def solve(a, b):\n    return sum(a) * sum(b)", "def solve(a, b):\n    return sum(a)"]),
    ("rotate_right", "def solve(xs: list[int], k: int) -> list[int]:\n    if not xs: return []\n    k %= len(xs)\n    return xs[-k:] + xs[:-k] if k else list(xs)", "Write `solve(xs: list[int], k: int) -> list[int]` rotating `xs` right by `k` steps.",
     ["assert solve([1, 2, 3, 4], 1) == [4, 1, 2, 3]", "assert solve([1, 2, 3], 3) == [1, 2, 3]", "assert solve([], 2) == []"],
     ["def solve(xs, k):\n    if not xs: return []\n    k %= len(xs)\n    return xs[k:] + xs[:k]", "def solve(xs, k):\n    return xs[::-1]", "def solve(xs, k):\n    return list(xs)"]),
    ("chunks", "def solve(xs: list[int], n: int) -> list[list[int]]:\n    return [xs[i:i+n] for i in range(0, len(xs), n)]", "Write `solve(xs: list[int], n: int) -> list[list[int]]` splitting `xs` into size-`n` slices.",
     ["assert solve([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]", "assert solve([], 3) == []"],
     ["def solve(xs, n):\n    return [xs[i:i+n] for i in range(0, len(xs) - n + 1, n)]", "def solve(xs, n):\n    return [xs]", "def solve(xs, n):\n    return [[x] for x in xs]"]),
    ("digit_sum", "def solve(n: int) -> int:\n    return sum(int(d) for d in str(abs(n)))", "Write `solve(n: int) -> int` returning sum of base-10 digits of `abs(n)`.",
     ["assert solve(1234) == 10", "assert solve(-509) == 14", "assert solve(0) == 0"],
     ["def solve(n):\n    return len(str(abs(n)))", "def solve(n):\n    return n % 10", "def solve(n):\n    return sum(int(d) for d in str(abs(n))) + 1"]),
    ("all_unique", "def solve(xs: list[int]) -> bool:\n    return len(xs) == len(set(xs))", "Write `solve(xs: list[int]) -> bool` returning True iff all elements in `xs` are distinct.",
     ["assert solve([1, 2, 3]) is True", "assert solve([3, 1, 2]) is True", "assert solve([1, 2, 1]) is False", "assert solve([]) is True"],
     ["def solve(xs):\n    return len(xs) > 0", "def solve(xs):\n    return xs == sorted(xs)", "def solve(xs):\n    return len(xs) != len(set(xs))"]),
    ("intersect_sorted", "def solve(a: list[int], b: list[int]) -> list[int]:\n    return sorted(set(a) & set(b))", "Write `solve(a: list[int], b: list[int]) -> list[int]` returning sorted unique common elements.",
     ["assert solve([3, 1, 2, 2], [2, 3, 4]) == [2, 3]", "assert solve([1], [2]) == []"],
     ["def solve(a, b):\n    return sorted(set(a) | set(b))", "def solve(a, b):\n    return sorted(set(a) - set(b))", "def solve(a, b):\n    return sorted(a)"]),
    ("median_num", "def solve(xs: list[float]) -> float:\n    s = sorted(xs)\n    m = len(s) // 2\n    return float(s[m]) if len(s) % 2 else (s[m-1] + s[m]) / 2.0", "Write `solve(xs: list[float]) -> float` returning the median of non-empty `xs`.",
     ["assert solve([3, 1, 2]) == 2.0", "assert solve([1, 2, 3, 4]) == 2.5", "assert solve([1, 2, 10]) == 2.0"],
     ["def solve(xs):\n    return sum(xs) / len(xs)", "def solve(xs):\n    s = sorted(xs); return float(s[len(s)//2])", "def solve(xs):\n    return float(xs[len(xs)//2])"]),
    ("matrix_trace", "def solve(mat: list[list[int]]) -> int:\n    return sum(mat[i][i] for i in range(len(mat)))", "Write `solve(mat: list[list[int]]) -> int` returning the trace of square matrix `mat`.",
     ["assert solve([[1, 2], [3, 9]]) == 10", "assert solve([[7]]) == 7"],
     ["def solve(mat):\n    return sum(mat[i][-1-i] for i in range(len(mat)))", "def solve(mat):\n    return sum(sum(r) for r in mat)", "def solve(mat):\n    return mat[0][0]"]),
    ("transpose", "def solve(mat: list[list[int]]) -> list[list[int]]:\n    return [list(col) for col in zip(*mat)]", "Write `solve(mat: list[list[int]]) -> list[list[int]]` transposing a matrix.",
     ["assert solve([[1, 2, 3], [4, 5, 6]]) == [[1, 4], [2, 5], [3, 6]]", "assert solve([]) == []"],
     ["def solve(mat):\n    return [r[::-1] for r in mat]", "def solve(mat):\n    return mat[::-1]", "def solve(mat):\n    return list(mat)"]),
    ("prefix_sums", "def solve(xs: list[int]) -> list[int]:\n    out = []; acc = 0\n    for x in xs: acc += x; out.append(acc)\n    return out", "Write `solve(xs: list[int]) -> list[int]` returning cumulative prefix sums.",
     ["assert solve([1, 2, 3]) == [1, 3, 6]", "assert solve([]) == []"],
     ["def solve(xs):\n    return [sum(xs[:i]) for i in range(len(xs))]", "def solve(xs):\n    return [sum(xs)] * len(xs)", "def solve(xs):\n    return list(xs)"]),
    ("is_power_of_two", "def solve(n: int) -> bool:\n    return n > 0 and (n & (n - 1)) == 0", "Write `solve(n: int) -> bool` returning True iff `n` is a positive power of 2.",
     ["assert solve(1) is True", "assert solve(16) is True", "assert solve(0) is False", "assert solve(6) is False"],
     ["def solve(n):\n    return (n & (n - 1)) == 0", "def solve(n):\n    return n > 0 and n % 2 == 0", "def solve(n):\n    return n > 1"]),
    ("invert_dict", "def solve(d: dict[str, int]) -> dict[int, list[str]]:\n    out: dict[int, list[str]] = {}\n    for k in sorted(d):\n        out.setdefault(d[k], []).append(k)\n    return out", "Write `solve(d: dict[str, int]) -> dict[int, list[str]]` grouping sorted keys by value.",
     ["assert solve({'b': 1, 'a': 1, 'c': 2}) == {1: ['a', 'b'], 2: ['c']}", "assert solve({}) == {}"],
     ["def solve(d):\n    return {v: [k] for k, v in d.items()}", "def solve(d):\n    return {v: k for k, v in d.items()}", "def solve(d):\n    return {}"]),
    ("caesar_shift", "def solve(s: str, k: int) -> str:\n    out = []\n    for ch in s:\n        if 'a' <= ch <= 'z': out.append(chr((ord(ch)-97+k)%26 + 97))\n        else: out.append(ch)\n    return ''.join(out)", "Write `solve(s: str, k: int) -> str` shifting lowercase ASCII `'a'..'z'` by `k` (preserving non-lowercase).",
     ["assert solve('xyz 1', 2) == 'zab 1'", "assert solve('abc', 0) == 'abc'"],
     ["def solve(s, k):\n    return ''.join(chr(ord(c)+k) if 'a'<=c<='z' else c for c in s)", "def solve(s, k):\n    return s", "def solve(s, k):\n    return solve_upper(s) if False else s.upper()"]),
    ("hamming_dist", "def solve(a: str, b: str) -> int:\n    return sum(x != y for x, y in zip(a, b))", "Write `solve(a: str, b: str) -> int` computing Hamming distance for equal-length strings.",
     ["assert solve('karolin', 'kathrin') == 3", "assert solve('000', '000') == 0"],
     ["def solve(a, b):\n    return sum(x == y for x, y in zip(a, b))", "def solve(a, b):\n    return abs(len(a) - len(b))", "def solve(a, b):\n    return len(set(a) ^ set(b))"]),
    ("longest_word", "def solve(s: str) -> str:\n    ws = s.split()\n    return max(ws, key=len) if ws else ''", "Write `solve(s: str) -> str` returning the first longest whitespace-separated word, or `''`.",
     ["assert solve('cat elephant dog giraffe') == 'elephant'", "assert solve('') == ''"],
     ["def solve(s):\n    ws = s.split(); return min(ws, key=len) if ws else ''", "def solve(s):\n    ws = s.split(); return sorted(ws)[-1] if ws else ''", "def solve(s):\n    return s.strip()"]),
    ("mode_int", "def solve(xs: list[int]) -> int:\n    best = xs[0]; cnts = {}\n    for x in xs: cnts[x] = cnts.get(x, 0) + 1\n    for x in xs:\n        if cnts[x] > cnts[best]: best = x\n    return best", "Write `solve(xs: list[int]) -> int` returning the most frequent integer (ties broken by first appearance).",
     ["assert solve([1, 2, 2, 3, 1, 2]) == 2", "assert solve([5, 6, 5, 6]) == 5"],
     ["def solve(xs):\n    return max(xs)", "def solve(xs):\n    return min(xs)", "def solve(xs):\n    return xs[-1]"]),
    ("camel_to_snake", "def solve(s: str) -> str:\n    out = []\n    for i, c in enumerate(s):\n        if c.isupper() and i > 0: out.append('_')\n        out.append(c.lower())\n    return ''.join(out)", "Write `solve(s: str) -> str` converting camelCase/PascalCase identifier to snake_case.",
     ["assert solve('camelCaseVar') == 'camel_case_var'", "assert solve('HttpError') == 'http_error'"],
     ["def solve(s):\n    return s.lower()", "def solve(s):\n    return '_' + s.lower()", "def solve(s):\n    return s.replace(' ', '_').lower()"]),
    ("valid_ipv4", "def solve(ip: str) -> bool:\n    ps = ip.split('.')\n    if len(ps) != 4: return False\n    for p in ps:\n        if not p.isdigit() or (len(p) > 1 and p[0] == '0') or not (0 <= int(p) <= 255): return False\n    return True", "Write `solve(ip: str) -> bool` checking canonical IPv4 dotted-quad format (no leading zeros).",
     ["assert solve('192.168.0.1') is True", "assert solve('256.1.1.1') is False", "assert solve('01.1.1.1') is False"],
     ["def solve(ip):\n    ps = ip.split('.')\n    return len(ps) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in ps)", "def solve(ip):\n    return ip.count('.') == 3", "def solve(ip):\n    ps = ip.split('.')\n    return len(ps) == 4 and all(p.isdigit() and 0 <= int(p) < 255 for p in ps)"]),
    ("gcd_list", "def solve(xs: list[int]) -> int:\n    import math\n    g = 0\n    for x in xs: g = math.gcd(g, x)\n    return g", "Write `solve(xs: list[int]) -> int` returning the GCD across all integers in `xs`.",
     ["assert solve([12, 18, 24]) == 6", "assert solve([7, 11]) == 1"],
     ["def solve(xs):\n    return min(xs)", "def solve(xs):\n    return max(xs)", "def solve(xs):\n    return xs[0]"]),
]


def _verify_code_task(gold_code: str, tests: list[str], wrongs: list[str], cid: str) -> None:
    ns: dict[str, Any] = {}
    exec(gold_code, ns)
    for t in tests:
        exec(t, ns)
    for idx, w in enumerate(wrongs):
        wns: dict[str, Any] = {}
        try:
            exec(w, wns)
            failed = False
            for t in tests:
                try:
                    exec(t, wns)
                except Exception:
                    failed = True
                    break
        except Exception:
            failed = True
        if not failed:
            raise AssertionError(f"{cid} subtle_wrong[{idx}] unexpectedly passed all tests!")


def _build_code() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    for i, (name, gold_code, desc, tests, wrongs) in enumerate(CODE_SPECS, start=1):
        cid = f"code_{i:03d}"
        _verify_code_task(gold_code, tests, wrongs, cid)
        tasks.append({
            "id": cid,
            "type": "code",
            "prompt": f"{desc} Write only valid Python code defining `solve`.",
            "gold_answer": gold_code,
            "rubric": "Code must define `solve` and pass all unit tests cleanly without syntax or edge-case errors.",
            "unit_tests": tests,
            "subtle_wrongs": wrongs,
        })
    return tasks


SUM_SPECS: list[tuple[str, str, str]] = [
    ("Optimistic Rollups", "Optimistic rollups batch thousands of Layer 2 transactions into compressed calldata or EIP-4844 blobs posted to Ethereum Layer 1. Validators assume state transitions are valid by default unless a watcher submits a fraud proof during a 7-day challenge window, at which point invalid batches are reverted and malicious proposers lose their staked bond.",
     "Optimistic rollups post compressed Layer 2 batches to Layer 1 and assume validity by default. Anyone can refute invalid state transitions within a 7-day challenge window via a fraud proof, slashing dishonest proposers."),
    ("ERC-8004 Registries", "ERC-8004 defines three minimal registries for autonomous agents: an IdentityRegistry based on ERC-721 NFTs, a ReputationRegistry storing client feedback signals, and a ValidationRegistry recording cryptographic validator attestations keyed by requestHash. Because ReputationRegistry permits permissionless feedback, naive averages suffer up to 90% Sybil distortion unless filtered against verified validation records.",
     "ERC-8004 pairs ERC-721 agent identities with ReputationRegistry feedback and ValidationRegistry attestations. Because feedback submission is permissionless, aggregating raw scores invites Sybil inflation unless gated by validation proofs."),
    ("Base Sepolia Blob Fees", "Ethereum's Dencun upgrade introduced EIP-4844 blob transactions, cutting Layer 2 data-availability costs by more than 90% compared to standard calldata. On Base Sepolia, execution gas prices routinely hover near 0.005 gwei, meaning a 196,000-gas escrow verification call costs less than two micro-ETH while blob base fees fluctuate with L1 congestion.",
     "EIP-4844 blobs drastically reduce L2 data-availability fees relative to calldata. On Base Sepolia, low L2 gas prices (~0.005 gwei) keep verification transaction fees under a few micro-ETH."),
    ("GPU Floating-Point Non-Determinism", "Even with temperature fixed at zero and a static PRNG seed, parallel GPU reductions during LLM inference execute floating-point additions in non-associative orders that depend on dynamic batch sizes and Mixture-of-Experts routing. Consequently, greedy decoding can diverge slightly across repeated calls on long free-form responses, breaking strict byte-for-byte hash comparisons.",
     "Fixed seed and temperature=0 do not guarantee bitwise determinism because GPU parallel reductions and dynamic batching alter floating-point rounding. Long generative outputs can therefore fail exact hash equality."),
    ("Verifier's Dilemma", "In optimistic verification systems where cheating is rare in equilibrium, rational verifiers spend real compute cost c to re-run jobs but almost never earn slashing rewards. Without randomized audit traps or mandatory verification bonds, lazy verifiers can blindly rubber-stamp outputs, eroding system safety back toward zero policing.",
     "The verifier's dilemma arises when rare fraud makes costly honest re-execution unprofitable for rational validators. Without audit incentives or bonds, lazy rubber-stamping threatens protocol safety."),
    ("Circuit Breaker Latency", "Automated DeFi circuit breakers pause token bridges when net 10-minute outflows exceed 15% of total value locked. While pausing caps catastrophic exploit losses, false-positive triggers during volatile market liquidations temporarily freeze legitimate user withdrawals for up to 4 hours until multisig guardians review on-chain telemetry.",
     "Circuit breakers halt bridge outflows above 15% TVL in 10 minutes to limit hack damage. Their main tradeoff is potential 4-hour withdrawal freezes during legitimate volatility spikes."),
    ("Tokenized Treasury Settlement", "Institutional tokenized treasury funds settle redemptions via atomic PvP swaps using USDC against permissioned ERC-3643 share tokens, cutting T+2 traditional clearing down to under 12 seconds. Compliance checks remain enforced on-chain via identity registries, preventing transfers to unverified wallets even on public rollups.",
     "Tokenized treasury platforms use atomic USDC swaps and ERC-3643 permissioned tokens to shrink settlement from T+2 to under 12 seconds while enforcing KYC allowlists on-chain."),
    ("Sybil Funder Clustering", "Empirical graph analysis of testnet airdrop and review sybils shows that 73% to 90% of fake identities trace back to a small cluster of shared funding EOAs within one or two hops. Excluding canonical L1-to-L2 bridge messengers prevents flagging legitimate users while catching coordinated faucet-funded wallet rings.",
     "Shared-first-funder clustering exposes 73% to 90% of coordinated Sybil wallets funded by one EOA. Whitelisting official L1-to-L2 bridges avoids false positives against honest users."),
]


def _build_summarization() -> list[dict[str, Any]]:
    topics_extra = [
        ("ZKML Inference Proofs", "Zero-knowledge machine learning (zkML) frameworks compile neural network matrix multiplications into arithmetic circuits so a verifier can check execution integrity in 1 to 3.7 seconds. However, prover throughput remains limited to roughly 86 to 174 tokens per minute on single-node consumer hardware, making synchronous proving impractical for interactive chatbots.",
         "zkML lets verifiers confirm neural inference in 1–3.7 seconds via arithmetic proofs, but single-node proving throughput (86–174 tok/min) creates severe latency bottlenecks."),
        ("Flashloan Governance Attacks", "Uncollateralized flashloans allow an attacker to borrow millions in governance tokens within a single block, pass an immediate treasury drain proposal, and repay the loan before transaction completion. Requiring snapshot-based voting delays of at least 24 hours between proposal creation and vote counting eliminates single-transaction governance capture.",
         "Flashloan attacks exploit same-block token borrows to hijack on-chain votes. Enforcing >=24-hour voting-power snapshots blocks single-transaction governance capture."),
        ("Reentrancy Guard Semantics", "Cross-function reentrancy occurs when an external ETH call invokes a fallback hook before internal accounting flags such as `settled` are updated. Following the Checks-Effects-Interactions pattern alongside a mutex lock (`nonReentrant`) ensures state mutations finalize prior to external value transfers.",
         "Updating state before external calls (Checks-Effects-Interactions) paired with `nonReentrant` mutex locks prevents malicious fallback hooks from draining funds repeatedly."),
        ("Database WAL Checkpointing", "SQLite in Write-Ahead Logging (WAL) mode appends modifications to a separate log file so concurrent readers observe a consistent snapshot without blocking writers. Periodic checkpointing merges committed WAL pages back into the main database file, bounding disk growth and speeding cold-start recovery.",
         "SQLite WAL mode decouples concurrent reads from writes by appending updates to a separate log, then periodically checkpoints pages back into the main database."),
    ]
    all_specs = (SUM_SPECS + topics_extra) * 4  # 12 * 4 = 48 -> take 40
    tasks: list[dict[str, Any]] = []
    domains = ["batch 1", "study 2", "cohort 3", "trial 4"]
    for i in range(1, 41):
        title, passage, gold = all_specs[i - 1]
        variant_tag = domains[(i - 1) // 12]
        tasks.append({
            "id": f"sum_{i:03d}",
            "type": "summarization",
            "prompt": f"Summarize the following text ({title}, {variant_tag}) in 2 concise, faithful sentences preserving key numbers and mechanisms:\n\n{passage}",
            "gold_answer": gold,
            "rubric": f"Must accurately summarize {title} mechanisms and quantitative figures from the passage without hallucinating or reversing causality.",
            "unit_tests": None,
            "subtle_wrongs": None,
        })
    return tasks


OPEN_SPECS: list[tuple[str, str]] = [
    ("Compare optimistic verification vs. zkML proofs for LLM agent escrows in 3 concise bullet points covering latency, cost, and trust assumptions.",
     "- Latency: Optimistic re-execution returns scores in ~1s upfront (plus a challenge window for settlement), whereas zkML proving takes minutes per response.\n- Cost: Optimistic checks pay only standard LLM API + L2 gas unless disputed, avoiding heavy prover GPUs.\n- Trust: Optimistic relies on at least one honest challenger and sufficient bond B, whereas zkML relies on cryptographic soundness."),
    ("Explain why a permissionless `slash()` function without a challenger bond enables requester griefing, and propose a 2-step fix.",
     "Without a challenger bond or on-chain fraud check, any requester can receive off-chain work and immediately call `slash()` to reclaim reward R while starving the honest agent. Fix: (1) require a challenger bond B_c escrowed on dispute, and (2) forfeit B_c to the agent if a re-verification/dispute check confirms valid execution."),
    ("Draft a concise 3-sentence postmortem explaining why `eth_getLogs` failed with HTTP 413 on Base Sepolia and how chunking resolves it.",
     "Queries spanning more than ~200 blocks exceeded the public Base Sepolia RPC node's payload limit, causing HTTP 413 failures during historical event sweeps. We updated the indexer to slice queries into bounded block windows with adaptive halving on 413 and exponential backoff on transient errors. Subsequent Base Sepolia sweeps completed with zero payload errors."),
    ("Describe two distinct defenses against cheaper-model substitution in verifiable AI APIs, noting one weakness of each.",
     "1. Deterministic hash commitments under fixed seed/temp catch model swaps on short outputs, but fail on GPU floating-point drift in long prose. 2. TEE/zkML attestations prove weights executed directly, but add hardware trust assumptions or prohibitive proving overhead."),
    ("Write a brief engineering checklist (3 items) for safely checkpointing long-running LLM evaluation scripts under strict daily rate limits.",
     "1. Append every completed result immediately to durable JSONL rather than buffering in memory.\n2. Track a monotonic key (task_id, class, sample_idx) in a checkpoint file so restarts skip completed rows cleanly.\n3. Enforce fixed request-rate pacing plus exponential backoff and graceful exit upon hitting daily quota."),
    ("Explain the role of canonical JSON serialization (`sort_keys=True`) before computing `keccak256` output hashes in Python.",
     "Dictionary insertion order can vary across runtimes or serialization steps, producing completely different byte strings for identical logical payloads. Sorting keys with compact separators before hashing ensures identical outputs always map to the exact same 32-byte `keccak256` commitment."),
    ("Outline how an agent reputation system should combine ERC-8004 `ValidationRegistry` proofs with `ReputationRegistry` scores.",
     "Because `ReputationRegistry.giveFeedback` is permissionless, raw averages can be drowned out by Sybil wallets funded by a single attacker. Weighting or filtering reviews so only accounts backed by settled `AgentEscrow` validations count—while clustering shared-first-funder EOAs—preserves true signal."),
    ("Summarize the tradeoff between bond size B and agent capital efficiency in optimistic AI marketplaces in 3 sentences.",
     "Raising bond B deters dishonest submissions whenever p(R+B) exceeds cheating savings and funds challenger bounties. However, locking high B across a 24-hour challenge window ties up agent working capital and raises entry barriers for small operators. Setting B dynamically based on R, gas cost c, and audit rate p balances safety against liquidity."),
    ("Write a 3-sentence explanation of why `temperature=0` does not guarantee bitwise reproducibility across Mixture-of-Experts LLM APIs.",
     "While `temperature=0` eliminates stochastic token sampling, server-side inference routes tokens dynamically across expert shards depending on concurrent user batches. Variations in parallel floating-point summation order nudge borderline logits enough to flip occasional token choices. Short arithmetic prompts stay stable, whereas multi-sentence summaries frequently diverge slightly."),
    ("Propose a 3-part evaluation rubric for grading whether a paraphrased summary preserves fidelity to a technical paragraph.",
     "1. Factual Accuracy: All numeric quantities, thresholds, and causal directions match the source text.\n2. Coverage: All primary mechanisms described in the paragraph remain present.\n3. Non-Contradiction: No fabricated entities or inverted conclusions are introduced."),
]


def _build_open_ended() -> list[dict[str, Any]]:
    contexts = ["Base Sepolia testnet", "enterprise deployment", "multi-agent marketplace", "audited production pipeline"]
    tasks: list[dict[str, Any]] = []
    for i in range(1, 41):
        prompt_base, gold = OPEN_SPECS[(i - 1) % 10]
        ctx = contexts[(i - 1) // 10]
        tasks.append({
            "id": f"open_{i:03d}",
            "type": "open_ended",
            "prompt": f"Context: {ctx}. {prompt_base}",
            "gold_answer": gold,
            "rubric": "Response must address all requested dimensions accurately, follow formatting constraints, and avoid contradicting domain mechanics.",
            "unit_tests": None,
            "subtle_wrongs": None,
        })
    return tasks


def main() -> int:
    rng = random.Random(42)
    by_type = {
        "arithmetic": _build_arithmetic(rng),
        "factual": _build_factual(),
        "code": _build_code(),
        "summarization": _build_summarization(),
        "open_ended": _build_open_ended(),
    }

    all_tasks: list[dict[str, Any]] = []
    for t_type, items in by_type.items():
        assert len(items) == 40, f"Expected 40 tasks for {t_type}, got {len(items)}"
        idxs = list(range(40))
        rng.shuffle(idxs)
        tune_set = set(idxs[:20])
        for idx, item in enumerate(items):
            item["split"] = "tune" if idx in tune_set else "test"
            all_tasks.append(item)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as fh:
        for row in all_tasks:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"Wrote {len(all_tasks)} tasks to {OUT_PATH} (20 tune / 20 test per type)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
