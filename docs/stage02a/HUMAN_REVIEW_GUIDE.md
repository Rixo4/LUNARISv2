# LUNARIS V3 — Human Annotation Review Guide & Checklist

**Current G0 Status:** `REVIEW_REQUIRED` (`0 / 192` tiles reviewed)  
**Source Integrity:** Original extracted archive (`scientific_data/extracted/bouldering2024`) is strictly read-only.

---

## 1. Launching the Review Workstation

From the repository root (`c:\Users\Admin\Desktop\Lunaris`), run:

```powershell
.\.venv\Scripts\python.exe -m ml.review_app.app --host 127.0.0.1 --port 8765
```

Then open in your browser:

`http://127.0.0.1:8765`

> Progress is saved immediately to `scientific_data/manifests/review/review_decisions.csv`, `review_progress.json`, and `annotation_corrections.json` on every decision. You may stop (`Ctrl+C`) and restart at any time without losing progress.

---

## 2. Review Queues (192 Total Tiles)

Select each queue from the top-left dropdown in order:

- [ ] **Queue 1 — Validation Tiles (`44` tiles):** `Validation Tiles (44)` (`evaluation_val`) — **Mandatory for G0**
- [ ] **Queue 2 — Test Tiles (`54` tiles, Held-Out):** `Test Tiles (54, Held-Out)` (`evaluation_test`) — **Mandatory for G0**
- [ ] **Queue 3 — Cold-Spot Empty (`10` tiles):** `Cold-Spot Empty (10)` (`coldspot_empty_10`) — **Mandatory for G0**
- [ ] **Queue 4 — Cold-Spot Stratified (`84` tiles):** `Cold-Spot Stratified (84)` (`coldspot_stratified`) — Recommended for mixed-provenance quality audit

---

## 3. Controls & Keyboard Shortcuts

- **Enter Reviewer ID** (top-right sidebar, required before saving any decision).
- **Zoom / Pan:** Mouse wheel to zoom, click-and-drag to pan, `0` to reset view.
- **Toggle Polygon Overlay:** `V` (amber `<= 5 px`, blue `> 5 px`).
- **Navigate:** `N` / `→` (Next), `P` / `←` (Previous).
- **Quality Flags:**
  - `C` — Incomplete coverage
  - Checkbox — Suspected missing boulders
  - Checkbox — Questionable annotations
- **Decisions:**
  - `A` — **Approve Tile** (passes tile for export)
  - `F` — **Request Correction** (requires comments; logs versioned revision in `annotation_corrections.json`)
  - `U` — **Mark Unresolved** (requires comments; keeps tile pending follow-up)
  - `R` — **Reject / Quarantine** (requires comments; excludes tile from export)

---

## 4. Safeguards Built Into the App

1. **No empty reviewer IDs:** All decisions require an explicit `reviewer_id` and UTC timestamp.
2. **Duplicate protection:** Re-submitting a tile requires explicit confirmation (`allow_update`).
3. **Held-out test protection:** Test tiles are clearly marked `test (HELD-OUT)`, and original label files in `scientific_data/extracted/` are never modified.
4. **Versioned corrections:** Correction requests and unresolved flags append numbered revisions to `annotation_corrections.json`.

---

## 5. Post-Review Validation (Run Only After Completing Mandatory Queues)

Once all `44` validation tiles, `54` test tiles, and `10` empty cold-spot tiles are reviewed:

```powershell
.\.venv-train\Scripts\python.exe -m ml.datasets.stage01c --tests-passed
.\.venv-train\Scripts\python.exe -m ml.training.readiness
.\.venv-train\Scripts\python.exe -m unittest discover -s tests -v
```
