from pathlib import Path

p = Path("docs/tap_dtn_v2_algorithm_specification.md")
text = p.read_text(encoding="utf-8")

# Update version to 1.4
text = text.replace("Document Version:** 1.3", "Document Version:** 1.4")
text = text.replace("Document Version: 1.3", "Document Version: 1.4")
text = text.replace("v1.3", "v1.4")

d6_block = """## D6: Complexity Analysis (Explicit)

Let \(N = |E|\) be the number of queued events, and let \(B\) be the total payload bytes hashed during integrity verification:
\[
B = \sum_{i=1}^{N} |\text{payload}_i| \text{ bytes}
\]
assuming SHA-256 hashing is linear in payload size.

### Time Complexity
1. **Integrity verification (SHA-256):** \(O(B)\).
2. **Deadline classification and scoring:** \(O(N)\).
3. **Sorting valid events by heuristic score:** \(O(N \log N)\).
4. **Duplicate/seen-event checks in memory:** Python `set`/`dict` lookups are expected \(O(1)\), contributing \(O(N)\).
5. **Feasibility scan and DB state updates:** Each event may perform a bounded number of state checks/updates. If SQLite primary-key B-tree indexing is used per query, each lookup/update is \(O(\log N)\), giving \(O(N \log N)\) for the scan. If claims are batched or backed by an in-memory hash index, the scan is expected \(O(N)\).
6. **Accounting finalization:** \(O(N)\).

**Total time complexity:**
\[
T(N, B) = O(N \log N + B)
\]

### Space Complexity
- In-memory event lists, scoring buffers, outcome categories, and duplicate hash sets require \(O(N)\) auxiliary space.
- Payload byte buffers and SQLite on-disk tables are excluded from auxiliary space.

**Total auxiliary space:** \(O(N)\), excluding payload storage.

---

"""

if "## D6:" not in text:
    if "## D7:" in text:
        text = text.replace("## D7:", d6_block + "## D7:", 1)
    else:
        text = text.rstrip() + "\n\n" + d6_block

p.write_text(text, encoding="utf-8")
verification = p.read_text(encoding="utf-8")
print("Version 1.4 present:", "1.4" in verification)
print("D6 present:", "## D6: Complexity Analysis" in verification)
print("Formula present:", "O(N \\log N + B)" in verification)
print("Line count:", len(verification.splitlines()))