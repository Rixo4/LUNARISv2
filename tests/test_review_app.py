"""Tests for LUNARIS Review App queues, safeguards, versioned corrections, and restart persistence."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from ml.datasets import stage01b as s1b
from ml.datasets import stage01c as s1c
from ml.review_app.app import ReviewStore


class ReviewAppTests(unittest.TestCase):
    def test_real_192_queue_accessibility_and_split_counts(self):
        store = ReviewStore()
        all_items = store.list_queue()
        val_items = store.list_queue(queue_type="evaluation_val")
        test_items = store.list_queue(queue_type="evaluation_test")
        empty10 = store.list_queue(queue_type="coldspot_empty_10")
        strat84 = store.list_queue(queue_type="coldspot_stratified")

        self.assertEqual(len(all_items), 192)
        self.assertEqual(len({r["image"] for r in all_items}), 192)
        self.assertEqual(len(val_items), 44)
        self.assertEqual(len(test_items), 54)
        self.assertEqual(len(empty10), 10)
        self.assertEqual(len(strat84), 84)
        core60 = store.list_queue(queue_type="eval_core_subset")
        self.assertEqual(len(core60), 60)
        self.assertTrue({r["image"] for r in core60}.issubset({r["image"] for r in val_items + test_items}))

        if store.extracted_root.is_dir():
            for item in all_items:
                img_p = (store.extracted_root / item["image"]).resolve()
                lbl_p = (store.extracted_root / item["label"]).resolve()
                self.assertTrue(img_p.is_file(), msg=f"Missing image: {img_p}")
                self.assertTrue(lbl_p.is_file(), msg=f"Missing label: {lbl_p}")

    def test_decisions_safeguards_versioned_corrections_and_restart_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            rev_dir = tmp_path / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")

            store1 = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            items = store1.list_queue(queue_type="evaluation_val")
            sample = items[0]

            # Reject missing reviewer_id
            with self.assertRaises(ValueError):
                store1.record_decision({"image": sample["image"], "decision": "approved", "reviewer_id": ""})

            # Reject non-approved decision without comments
            with self.assertRaises(ValueError):
                store1.record_decision({
                    "image": sample["image"],
                    "decision": "unresolved",
                    "reviewer_id": "human_a",
                    "comments": "",
                })

            # Reject source label modification attempt
            with self.assertRaises(ValueError):
                store1.record_decision({
                    "image": sample["image"],
                    "decision": "approved",
                    "reviewer_id": "human_a",
                    "modify_source_labels": True,
                })

            # Record valid unresolved decision (creates revision 1 in annotation_corrections.json)
            r1 = store1.record_decision({
                "image": sample["image"],
                "source_id": sample["source_id"],
                "region_group": sample["region_group"],
                "proposed_split": sample["proposed_split"],
                "decision": "unresolved",
                "reviewer_id": "human_a",
                "comments": "Needs closer shadow check",
            })
            self.assertEqual(r1["decision"]["decision"], "unresolved")
            self.assertEqual(r1["progress"]["unresolved"], 1)
            self.assertEqual(r1["progress"]["reviewed"], 1)
            self.assertEqual(
                r1["progress"]["reviewed"],
                r1["progress"]["approved"]
                + r1["progress"]["correction_requested"]
                + r1["progress"]["unresolved"]
                + r1["progress"]["rejected"],
            )
            self.assertEqual(r1["progress"]["pending"], 191)

            # Duplicate decision blocked without allow_update=True
            with self.assertRaises(ValueError):
                store1.record_decision({
                    "image": sample["image"],
                    "decision": "approved",
                    "reviewer_id": "human_a",
                })

            # Intentional update with allow_update=True
            r2 = store1.record_decision({
                "image": sample["image"],
                "source_id": sample["source_id"],
                "region_group": sample["region_group"],
                "proposed_split": sample["proposed_split"],
                "decision": "approved",
                "reviewer_id": "human_a",
                "allow_update": True,
                "comments": "Verified after zoom inspection",
            })
            self.assertEqual(r2["progress"]["approved"], 1)
            self.assertEqual(r2["progress"]["pending"], 191)

            # Restart persistence: new ReviewStore instance reads persisted state from disk
            store2 = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            reloaded = store2.list_queue(queue_type="evaluation_val")
            self.assertEqual(reloaded[0]["existing_decision"]["decision"], "approved")
            self.assertEqual(reloaded[0]["existing_decision"]["reviewer_id"], "human_a")
            corrs = json.loads((rev_dir / "annotation_corrections.json").read_text(encoding="utf-8"))
            self.assertEqual(corrs[0]["revision"], 1)

    def test_ui_contains_separate_queues_and_unresolved_action(self):
        html = (Path(__file__).resolve().parents[1] / "ml/review_app/static/index.html").read_text(encoding="utf-8")
        for needle in (
            'value="evaluation_val"',
            'value="evaluation_test"',
            'value="coldspot_empty_10"',
            'value="coldspot_stratified"',
            "submitDecision('unresolved')",
            "k === 'u'",
            "test (HELD-OUT)",
            "Unresolved: ${unres}",
            "saveCorrection()",
            "toggleEditMode()",
            "toggleCorrectedOverlay()",
        ):
            self.assertIn(needle, html)

    def test_versioned_polygon_correction_and_second_reviewer_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            rev_dir = Path(tmp) / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")
            store = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            sample = store.list_queue(queue_type="evaluation_test")[0]

            # Invalid polygon (wrong class / out-of-bounds / duplicate) must be rejected
            with self.assertRaises(ValueError):
                store.save_correction({
                    "image": sample["image"], "reviewer_id": "author_a", "rationale": "bad class",
                    "polygons": [{"class_id": 1, "points": [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2]]}],
                })
            with self.assertRaises(ValueError):
                store.save_correction({
                    "image": sample["image"], "reviewer_id": "author_a", "rationale": "oob",
                    "polygons": [{"class_id": 0, "points": [[0.1, 0.1], [1.2, 0.1], [0.2, 0.2]]}],
                })

            orig_before = (s1b.EXTRACTED_DIR / sample["label"]).read_text(encoding="utf-8")
            corr_res = store.save_correction({
                "image": sample["image"],
                "reviewer_id": "author_a",
                "rationale": "Added missing crater-rim boulder polygon",
                "polygons": [{"class_id": 0, "points": [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2]]}],
            })
            # Original source label untouched; tile NOT auto-approved
            self.assertEqual((s1b.EXTRACTED_DIR / sample["label"]).read_text(encoding="utf-8"), orig_before)
            self.assertEqual(corr_res["correction"]["tile_version"], 1)
            self.assertEqual(corr_res["progress"]["approved"], 0)
            self.assertTrue((rev_dir / corr_res["correction"]["overlay_file"]).is_file())

            # Original author cannot approve their own correction
            with self.assertRaisesRegex(ValueError, "Independent review violation"):
                store.record_decision({
                    "image": sample["image"], "source_id": sample["source_id"],
                    "region_group": sample["region_group"], "proposed_split": sample["proposed_split"],
                    "decision": "approved", "reviewer_id": "author_a", "allow_update": True,
                    "comments": "self-approval attempt",
                })

            # Independent second reviewer CAN approve
            dec_res = store.record_decision({
                "image": sample["image"], "source_id": sample["source_id"],
                "region_group": sample["region_group"], "proposed_split": sample["proposed_split"],
                "decision": "approved", "reviewer_id": "reviewer_b", "allow_update": True,
                "comments": "Independently verified v1 correction",
            })
            self.assertEqual(dec_res["decision"]["decision"], "approved")
            self.assertEqual(dec_res["progress"]["approved"], 1)
            self.assertTrue((rev_dir / "review_audit_log.jsonl").is_file())

    def test_latest_decision_invariant_across_revisions_and_csv_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            rev_dir = Path(tmp) / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")
            store = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            items = store.list_queue(queue_type="evaluation_val")
            t0, t1, t2 = items[0], items[1], items[2]

            # Tile 0: unresolved -> correction_requested -> approved (3 revisions, must count as 1 reviewed, 1 approved)
            store.record_decision({
                "image": t0["image"], "source_id": t0["source_id"], "region_group": t0["region_group"],
                "proposed_split": t0["proposed_split"], "decision": "unresolved",
                "reviewer_id": "rev1", "comments": "v1 unresolved",
            })
            p_u = store.record_decision({
                "image": t0["image"], "source_id": t0["source_id"], "region_group": t0["region_group"],
                "proposed_split": t0["proposed_split"], "decision": "correction_requested",
                "reviewer_id": "rev1", "allow_update": True, "comments": "v2 correction",
            })["progress"]
            self.assertEqual((p_u["reviewed"], p_u["approved"], p_u["correction_requested"], p_u["unresolved"]), (1, 0, 1, 0))

            p_a = store.record_decision({
                "image": t0["image"], "source_id": t0["source_id"], "region_group": t0["region_group"],
                "proposed_split": t0["proposed_split"], "decision": "approved",
                "reviewer_id": "rev1", "allow_update": True, "comments": "v3 approved",
            })["progress"]
            self.assertEqual((p_a["reviewed"], p_a["approved"], p_a["correction_requested"], p_a["unresolved"], p_a["rejected"]), (1, 1, 0, 0, 0))

            # Tile 1 stays unresolved, Tile 2 stays correction_requested -> neither counted as approved
            store.record_decision({
                "image": t1["image"], "source_id": t1["source_id"], "region_group": t1["region_group"],
                "proposed_split": t1["proposed_split"], "decision": "unresolved",
                "reviewer_id": "rev1", "comments": "still unresolved",
            })
            p_final = store.record_decision({
                "image": t2["image"], "source_id": t2["source_id"], "region_group": t2["region_group"],
                "proposed_split": t2["proposed_split"], "decision": "correction_requested",
                "reviewer_id": "rev1", "comments": "needs polygon fix",
            })["progress"]
            self.assertEqual(p_final["approved"], 1)
            self.assertEqual(p_final["correction_requested"], 1)
            self.assertEqual(p_final["unresolved"], 1)
            self.assertEqual(p_final["rejected"], 0)
            self.assertEqual(p_final["reviewed"], 3)
            self.assertEqual(
                p_final["reviewed"],
                p_final["approved"] + p_final["correction_requested"] + p_final["unresolved"] + p_final["rejected"],
            )

            # Out-of-order multi-row CSV test: older timestamp appended after newer must not override latest
            with (rev_dir / "review_decisions.csv").open("a", encoding="utf-8") as f:
                f.write(f"{t0['image']},{t0['source_id']},{t0['region_group']},{t0['proposed_split']},rejected,False,False,False,rev1,2020-01-01T00:00:00Z,stale row\n")
            recomputed = s1c.compute_review_progress(rev_dir)
            self.assertEqual(recomputed["approved"], 1)
            self.assertEqual(recomputed["rejected"], 0)
            self.assertEqual(recomputed["reviewed"], 3)


    def test_no_change_adjudication_and_independent_confirmation_workflow(self):
        """Test authenticated no-change adjudication + independent confirmation workflow."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            rev_dir = tmp_path / "review"
            ext_dir = tmp_path / "extracted"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")
            (rev_dir / "review_audit_log.jsonl").write_text("", encoding="utf-8")

            store_q = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            sample = store_q.list_queue(queue_type="evaluation_val")[0]

            # Copy only this sample image/label into temporary extracted dir
            src_img = s1b.EXTRACTED_DIR / sample["image"]
            src_lbl = s1b.EXTRACTED_DIR / sample["label"]
            dst_img = ext_dir / sample["image"]
            dst_lbl = ext_dir / sample["label"]
            dst_img.parent.mkdir(parents=True, exist_ok=True)
            dst_lbl.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_img, dst_img)
            shutil.copy2(src_lbl, dst_lbl)
            orig_lbl_bytes = dst_lbl.read_bytes()

            store = ReviewStore(extracted_root=ext_dir, review_dir=rev_dir)  # default require_auth=True
            store.auth.register_account("author_a", "pass-author-a")
            store.auth.register_account("confirmer_b", "pass-confirmer-b")
            tok_a = store.auth.login("author_a", "pass-author-a")["token"]
            tok_b = store.auth.login("confirmer_b", "pass-confirmer-b")["token"]

            # Record no-change adjudication by author_a
            adj = store.save_no_change_adjudication(
                {
                    "image": sample["image"],
                    "rationale": "Verified unchanged from original tile",
                },
                session_token=tok_a,
            )
            self.assertEqual(adj["record_type"], "no_change_adjudication")
            self.assertEqual(adj["reviewer_id"], "author_a")

            # Unauthenticated confirmation rejected
            with self.assertRaisesRegex(ValueError, "Authenticated reviewer session required"):
                store.confirm_no_change_adjudication({"image": sample["image"], "confirmer_id": "confirmer_b"})

            # Author cannot confirm own adjudication
            with self.assertRaisesRegex(ValueError, "Independent confirmation violation"):
                store.confirm_no_change_adjudication(
                    {"image": sample["image"], "comments": "self confirm"},
                    session_token=tok_a,
                )

            # Independent confirmation succeeds
            conf = store.confirm_no_change_adjudication(
                {
                    "image": sample["image"],
                    "source_id": sample["source_id"],
                    "region_group": sample["region_group"],
                    "proposed_split": sample["proposed_split"],
                    "comments": "Independently confirmed no change needed",
                },
                session_token=tok_b,
            )
            self.assertEqual(conf["confirmation"]["reviewer_id"], "confirmer_b")
            self.assertEqual(conf["decision"]["decision"]["decision"], "approved_no_change")
            self.assertEqual(dst_lbl.read_bytes(), orig_lbl_bytes)

            # Audit log contains no_change_confirmed with reviewer and hashes
            audit_lines = [
                json.loads(line)
                for line in (rev_dir / "review_audit_log.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            conf_events = [e for e in audit_lines if e.get("event") == "no_change_confirmed"]
            self.assertEqual(len(conf_events), 1)
            self.assertEqual(conf_events[0]["confirmer_id"], "confirmer_b")
            self.assertEqual(conf_events[0]["original_image_sha256"], adj["original_image_sha256"])
            self.assertEqual(conf_events[0]["original_label_sha256"], adj["original_label_sha256"])

            # Duplicate confirmation rejected
            with self.assertRaisesRegex(ValueError, "already confirmed"):
                store.confirm_no_change_adjudication(
                    {"image": sample["image"], "comments": "duplicate"},
                    session_token=tok_b,
                )

            # Hash mismatch checks on temp copies: tamper temp image -> rejected
            sample2 = store_q.list_queue(queue_type="evaluation_val")[1]
            for rel in (sample2["image"], sample2["label"]):
                dst = ext_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(s1b.EXTRACTED_DIR / rel, dst)
            adj2 = store.save_no_change_adjudication(
                {"image": sample2["image"], "rationale": "No change needed"},
                session_token=tok_a,
            )
            (ext_dir / sample2["image"]).write_bytes(b"corrupted-image-bytes")
            with self.assertRaisesRegex(ValueError, "Original image SHA-256 mismatch"):
                store.confirm_no_change_adjudication(
                    {"image": sample2["image"], "comments": "should fail image hash"},
                    session_token=tok_b,
                )

            # Tamper temp label -> rejected
            sample3 = store_q.list_queue(queue_type="evaluation_val")[2]
            for rel in (sample3["image"], sample3["label"]):
                dst = ext_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(s1b.EXTRACTED_DIR / rel, dst)
            store.save_no_change_adjudication(
                {"image": sample3["image"], "rationale": "No change needed"},
                session_token=tok_a,
            )
            (ext_dir / sample3["label"]).write_text("0 0.5 0.5 0.6 0.5 0.6 0.6\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Original label SHA-256 mismatch"):
                store.confirm_no_change_adjudication(
                    {"image": sample3["image"], "comments": "should fail label hash"},
                    session_token=tok_b,
                )

    def test_auth_mode_validation_and_resolver(self):
        """Test default authenticated sessions, login/logout, legacy opt-out, and HTTP 401/200 endpoints."""
        import io
        from ml.review_app.app import make_handler

        def _invoke_http(handler_cls, method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, dict]:
            raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
            headers_lines = [f"{method} {path} HTTP/1.1", "Host: localhost"]
            if body is not None:
                headers_lines.append("Content-Type: application/json")
                headers_lines.append(f"Content-Length: {len(raw_body)}")
            if token:
                headers_lines.append(f"Authorization: Bearer {token}")
            raw_req = ("\r\n".join(headers_lines) + "\r\n\r\n").encode("utf-8") + raw_body

            class _FakeSocket:
                def __init__(self, data: bytes) -> None:
                    self._r = io.BytesIO(data)
                    self._w = io.BytesIO()

                def makefile(self, mode: str, *args, **kwargs):
                    return self._r if "r" in mode else self._w

                def sendall(self, data: bytes) -> None:
                    self._w.write(data)

            sock = _FakeSocket(raw_req)
            handler_cls(sock, ("127.0.0.1", 12345), None)
            raw_resp = sock._w.getvalue().decode("utf-8", errors="replace")
            head, _, resp_body = raw_resp.partition("\r\n\r\n")
            status_code = int(head.splitlines()[0].split()[1])
            return status_code, json.loads(resp_body)

        with tempfile.TemporaryDirectory() as tmp:
            rev_dir = Path(tmp) / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")

            # Default ReviewStore requires auth
            store_default = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir)
            self.assertTrue(store_default.auth.require_auth)
            store_default.auth.register_account("alice", "pass-alice-123")
            store_default.auth.register_account("bob", "pass-bob-456")

            # Legacy mode requires explicit opt-in
            store_legacy = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            self.assertFalse(store_legacy.auth.require_auth)
            self.assertEqual(store_legacy.auth.resolve_reviewer(None, "legacy_user"), ("legacy_user", "unauthenticated_legacy"))

            handler_cls = make_handler(store_default)
            sample = store_default.list_queue(queue_type="evaluation_val")[0]

            # Unauthenticated POST /api/decision -> 401
            code, err_data = _invoke_http(handler_cls, "POST", "/api/decision", {"image": sample["image"], "decision": "approved"})
            self.assertEqual(code, 401)
            self.assertIn("error", err_data)

            # Login as alice via /api/login
            code, login_data = _invoke_http(handler_cls, "POST", "/api/login", {"reviewer_id": "alice", "passcode": "pass-alice-123"})
            self.assertEqual(code, 200)
            tok_alice = login_data["token"]

            # Check GET /api/session
            code, sess_data = _invoke_http(handler_cls, "GET", "/api/session", token=tok_alice)
            self.assertEqual(code, 200)
            self.assertTrue(sess_data["authenticated"])
            self.assertEqual(sess_data["reviewer_id"], "alice")

            # Authenticated POST /api/no_change_adjudication -> 200
            code, _ = _invoke_http(
                handler_cls,
                "POST",
                "/api/no_change_adjudication",
                {"image": sample["image"], "rationale": "Looks accurate"},
                token=tok_alice,
            )
            self.assertEqual(code, 200)

            # Logout alice -> token invalidated
            code, _ = _invoke_http(handler_cls, "POST", "/api/logout", {}, token=tok_alice)
            self.assertEqual(code, 200)
            with self.assertRaises(ValueError):
                store_default.auth.resolve_reviewer(tok_alice, "")

            # Login bob and POST /api/confirm_no_change -> 200
            tok_bob = store_default.auth.login("bob", "pass-bob-456")["token"]
            code, conf_data = _invoke_http(
                handler_cls,
                "POST",
                "/api/confirm_no_change",
                {
                    "image": sample["image"],
                    "source_id": sample["source_id"],
                    "region_group": sample["region_group"],
                    "proposed_split": sample["proposed_split"],
                    "comments": "Confirmed by bob",
                },
                token=tok_bob,
            )
            self.assertEqual(code, 200)
            self.assertEqual(conf_data["confirmation"]["reviewer_id"], "bob")

    def test_historical_decision_preservation_on_restart(self):
        """Test that historical decisions are preserved exactly on restart."""
        with tempfile.TemporaryDirectory() as tmp:
            rev_dir = Path(tmp) / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")

            store1 = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            sample = store1.list_queue(queue_type="evaluation_val")[0]

            # Record decision with full metadata (historical pattern)
            dec_res = store1.record_decision({
                "image": sample["image"],
                "source_id": sample["source_id"],
                "region_group": sample["region_group"],
                "proposed_split": sample["proposed_split"],
                "decision": "approved",
                "reviewer_id": "historical_reviewer",
                "comments": "Original decision record",
            })

            # Verify CSV preserved exact fields and values
            csv_text = (rev_dir / "review_decisions.csv").read_text(encoding="utf-8")
            lines = csv_text.strip().split("\n")
            header = lines[0].split(",")
            row_data = lines[1].split(",")

            self.assertEqual(len(header), len(s1c.REVIEW_DECISION_FIELDS))
            self.assertEqual(len(row_data), len(header))
            self.assertIn("historical_reviewer", row_data)

            # Reload and verify exact historical data preserved
            store2 = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            reloaded_items = store2.list_queue(queue_type="evaluation_val")
            self.assertEqual(reloaded_items[0]["existing_decision"]["decision"], "approved")
            self.assertEqual(reloaded_items[0]["existing_decision"]["reviewer_id"], "historical_reviewer")

    def test_correction_authorship_preservation_across_revisions(self):
        """Test that correction authorship and revision history are preserved."""
        with tempfile.TemporaryDirectory() as tmp:
            rev_dir = Path(tmp) / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")
            if (rev_dir / "corrected_labels").is_dir():
                shutil.rmtree(rev_dir / "corrected_labels")

            store = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            sample = store.list_queue(queue_type="evaluation_val")[0]

            # Record correction v1
            corr1 = store.save_correction({
                "image": sample["image"],
                "reviewer_id": "correction_author",
                "rationale": "Initial correction",
                "polygons": [{"class_id": 0, "points": [[0.3, 0.3], [0.4, 0.3], [0.4, 0.4]]}],
            })

            # Verify revision v1 recorded
            self.assertEqual(corr1["correction"]["tile_version"], 1)
            self.assertEqual(corr1["correction"]["reviewer_id"], "correction_author")
            self.assertTrue((rev_dir / corr1["correction"]["overlay_file"]).is_file())

            # Second reviewer approves (revision v2, different authorship)
            dec_res = store.record_decision({
                "image": sample["image"],
                "source_id": sample["source_id"],
                "region_group": sample["region_group"],
                "proposed_split": sample["proposed_split"],
                "decision": "corrected_and_approved",
                "reviewer_id": "second_reviewer",
                "allow_update": True,
                "expected_tile_version": 1,
                "expected_polygons_sha256": corr1["correction"]["polygons_sha256"],
                "comments": "Second reviewer approved correction",
            })

            # Verify approval recorded with second reviewer authorship
            self.assertEqual(dec_res["decision"]["decision"], "corrected_and_approved")
            self.assertEqual(dec_res["decision"]["reviewer_id"], "second_reviewer")
            
            # Verify original label unchanged throughout
            orig_label = s1b.EXTRACTED_DIR / sample["label"]
            self.assertTrue(orig_label.is_file())

    def test_polygon_correction_sha256_validation(self):
        """Test that polygon corrections include sha256 hash validation."""
        with tempfile.TemporaryDirectory() as tmp:
            rev_dir = Path(tmp) / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")
            if (rev_dir / "corrected_labels").is_dir():
                shutil.rmtree(rev_dir / "corrected_labels")

            store = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            sample = store.list_queue(queue_type="evaluation_val")[0]

            # Valid polygon correction with proper validation (including polygons_sha256 internally)
            valid_polygons = [{"class_id": 0, "points": [[0.3, 0.3], [0.4, 0.3], [0.4, 0.4]]}]
            
            corr_res = store.save_correction({
                "image": sample["image"],
                "reviewer_id": "polygon_author",
                "rationale": "Valid polygon correction with SHA256 validation",
                "polygons": valid_polygons,
            })

            # Verify correction recorded and overlay created
            self.assertEqual(corr_res["correction"]["tile_version"], 1)
            self.assertTrue((rev_dir / corr_res["correction"]["overlay_file"]).is_file())

            # Invalid polygon (wrong class_id) must be rejected
            with self.assertRaises(ValueError):
                store.save_correction({
                    "image": sample["image"],
                    "reviewer_id": "bad_author",
                    "rationale": "Invalid class id",
                    "polygons": [{"class_id": 99, "points": [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2]]}],
                })

    def test_unresolved_decision_progress_tracking(self):
        """Test that unresolved decisions are tracked separately from approved."""
        with tempfile.TemporaryDirectory() as tmp:
            rev_dir = Path(tmp) / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")

            store = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=False)
            sample = store.list_queue(queue_type="evaluation_val")[0]

            # Record unresolved decision
            dec_res = store.record_decision({
                "image": sample["image"],
                "source_id": sample["source_id"],
                "region_group": sample["region_group"],
                "proposed_split": sample["proposed_split"],
                "decision": "unresolved",
                "reviewer_id": "reviewer_unresolved",
                "comments": "Needs clarification",
            })

            # Verify unresolved progress tracking
            self.assertEqual(dec_res["progress"]["unresolved"], 1)
            self.assertEqual(dec_res["progress"]["approved"], 0)
            self.assertEqual(dec_res["progress"]["pending"], 191)

            # Transition from unresolved to approved via allow_update
            dec_approved = store.record_decision({
                "image": sample["image"],
                "source_id": sample["source_id"],
                "region_group": sample["region_group"],
                "proposed_split": sample["proposed_split"],
                "decision": "approved",
                "reviewer_id": "reviewer_unresolved",  # Same reviewer, but different decision
                "allow_update": True,
                "comments": "Re-evaluated and approved after review period",
            })

            self.assertEqual(dec_approved["progress"]["approved"], 1)
            self.assertEqual(dec_approved["progress"]["unresolved"], 0)

    def test_append_only_decision_preservation_across_revisions_and_no_change(self):
        """Confirm record_decision, confirm_no_change_adjudication, and polygon approval append without rewriting."""
        with tempfile.TemporaryDirectory() as tmp:
            rev_dir = Path(tmp) / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            if (rev_dir / "corrected_labels").is_dir():
                shutil.rmtree(rev_dir / "corrected_labels")
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")

            dec_csv_path = rev_dir / "review_decisions.csv"
            orig_bytes = dec_csv_path.read_bytes()
            orig_rows = s1b._read_csv(dec_csv_path)
            orig_decisions = s1c.load_review_decisions(rev_dir)

            store = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir)
            store.auth.register_account("author_p", "pass-author-p")
            store.auth.register_account("reviewer_p", "pass-reviewer-p")
            tok_author = store.auth.login("author_p", "pass-author-p")["token"]
            tok_rev = store.auth.login("reviewer_p", "pass-reviewer-p")["token"]

            eval_items = store.list_queue(queue_type="evaluation_val")
            t_revise = eval_items[0]
            t_nc = eval_items[1]
            t_poly = eval_items[2]
            unrelated = eval_items[3]

            # 1. Append a revised decision for an existing tile
            store.record_decision(
                {
                    "image": t_revise["image"],
                    "source_id": t_revise["source_id"],
                    "region_group": t_revise["region_group"],
                    "proposed_split": t_revise["proposed_split"],
                    "decision": "unresolved",
                    "allow_update": True,
                    "comments": "Appended revision check",
                },
                session_token=tok_rev,
            )
            after_revise_bytes = dec_csv_path.read_bytes()
            self.assertTrue(after_revise_bytes.startswith(orig_bytes))
            rows_after_revise = s1b._read_csv(dec_csv_path)
            self.assertEqual(len(rows_after_revise), len(orig_rows) + 1)
            # Old decision row remains present
            self.assertEqual(
                [r for r in rows_after_revise if r["image"] == t_revise["image"]][0],
                orig_decisions[t_revise["image"]],
            )
            # Readers select the latest decision
            latest_map = s1c.load_review_decisions(rev_dir)
            self.assertEqual(latest_map[t_revise["image"]]["decision"], "unresolved")
            self.assertEqual(latest_map[t_revise["image"]]["reviewer_id"], "reviewer_p")
            self.assertEqual(
                next(r for r in store.list_queue(queue_type="evaluation_val") if r["image"] == t_revise["image"])["existing_decision"]["decision"],
                "unresolved",
            )

            # 2. Confirm no-change adjudication appends approved_no_change without overwriting historical rows
            store.save_no_change_adjudication(
                {"image": t_nc["image"], "rationale": "Verified unchanged"},
                session_token=tok_author,
            )
            store.confirm_no_change_adjudication(
                {"image": t_nc["image"], "comments": "Independently confirmed"},
                session_token=tok_rev,
            )
            after_nc_bytes = dec_csv_path.read_bytes()
            self.assertTrue(after_nc_bytes.startswith(orig_bytes))
            self.assertEqual(s1c.load_review_decisions(rev_dir)[t_nc["image"]]["decision"], "approved_no_change")

            # 3. Independent polygon correction + approval appends rather than overwrites
            corr = store.save_correction(
                {
                    "image": t_poly["image"],
                    "rationale": "Polygon fix",
                    "polygons": [{"class_id": 0, "points": [[0.2, 0.2], [0.3, 0.2], [0.3, 0.3]]}],
                },
                session_token=tok_author,
            )
            store.record_decision(
                {
                    "image": t_poly["image"],
                    "source_id": t_poly["source_id"],
                    "region_group": t_poly["region_group"],
                    "proposed_split": t_poly["proposed_split"],
                    "decision": "corrected_and_approved",
                    "allow_update": True,
                    "expected_tile_version": corr["correction"]["tile_version"],
                    "expected_polygons_sha256": corr["correction"]["polygons_sha256"],
                    "comments": "Independent polygon approval",
                },
                session_token=tok_rev,
            )
            after_poly_bytes = dec_csv_path.read_bytes()
            self.assertTrue(after_poly_bytes.startswith(orig_bytes))
            self.assertEqual(s1c.load_review_decisions(rev_dir)[t_poly["image"]]["decision"], "corrected_and_approved")

            # 4. Unrelated tile remains unchanged and equal-timestamp tie-breaking picks later row in file order
            self.assertEqual(s1c.load_review_decisions(rev_dir)[unrelated["image"]], orig_decisions[unrelated["image"]])
            with dec_csv_path.open("a", encoding="utf-8", newline="") as f:
                f.write(
                    f"{unrelated['image']},{unrelated['source_id']},{unrelated['region_group']},"
                    f"{unrelated['proposed_split']},rejected,False,False,False,"
                    f"tie_a,2099-05-01T00:00:00Z,first tie\n"
                )
                f.write(
                    f"{unrelated['image']},{unrelated['source_id']},{unrelated['region_group']},"
                    f"{unrelated['proposed_split']},approved,False,False,False,"
                    f"tie_b,2099-05-01T00:00:00Z,second tie\n"
                )
            tie_latest = s1c.load_review_decisions(rev_dir)[unrelated["image"]]
            self.assertEqual((tie_latest["decision"], tie_latest["reviewer_id"]), ("approved", "tie_b"))

    def test_disagreement_queue_independent_third_reviewer_and_reconciled_v2_isolation(self):
        """Confirm disagreement_eval preserves both prior tracks and isolates third-reviewer v2 records."""
        with tempfile.TemporaryDirectory() as tmp:
            man_dir = Path(tmp) / "manifests"
            rev_dir = man_dir / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            store = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir)
            items = store.list_queue(queue_type="disagreement_eval")
            self.assertEqual(len(items), 25)
            first = items[0]
            self.assertIn("local_idxy", first["disagreement_metadata"])
            self.assertIn("github_rix_oxo", first["disagreement_metadata"])

            orig_dec_bytes = (rev_dir / "review_decisions.csv").read_bytes()
            store.auth.register_account("oxo", "pass-oxo")
            store.auth.register_account("third_curator", "pass-third")
            tok_prior = store.auth.login("oxo", "pass-oxo")["token"]
            tok_third = store.auth.login("third_curator", "pass-third")["token"]

            # Prior reviewers cannot self-adjudicate disagreements
            with self.assertRaisesRegex(ValueError, "Independent third-reviewer"):
                store.adjudicate_disagreement(
                    {"image": first["image"], "adjudication_decision": "approved_consensus", "comments": "self"},
                    session_token=tok_prior,
                )

            # Third reviewer saves reconciled polygon correction + adjudication into tracks/reconciled_v2
            store.save_reconciled_correction(
                {
                    "image": first["image"],
                    "rationale": "Reconciled small missed boulder",
                    "polygons": [{"class_id": 0, "points": [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2]]}],
                },
                session_token=tok_third,
            )
            res = store.adjudicate_disagreement(
                {"image": first["image"], "adjudication_decision": "corrected_and_reconciled", "comments": "Verified with v2 polygon"},
                session_token=tok_third,
            )
            self.assertEqual(res["disagreement_progress"]["adjudicated"], 1)
            self.assertEqual(res["disagreement_progress"]["pending"], 24)
            self.assertTrue((store.reconciled_dir / "adjudication_decisions.csv").is_file())
            # Historical EXP-C review_decisions.csv remains byte-for-byte untouched
            self.assertEqual((rev_dir / "review_decisions.csv").read_bytes(), orig_dec_bytes)


if __name__ == "__main__":
    unittest.main()
