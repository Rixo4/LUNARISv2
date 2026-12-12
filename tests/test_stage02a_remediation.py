"""Regression and end-to-end tests for Stage 02A G0 remediation safeguards."""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from ml.datasets import stage01b as s1b
from ml.datasets import stage01c as s1c
from ml.review_app.app import ReviewStore
from ml.review_app.corrections import (
    record_no_change_adjudication,
    regenerate_lf_v2_from_v1,
    save_polygon_correction,
)


class Stage02ARemediationTests(unittest.TestCase):
    def test_01_crlf_lf_regeneration_preserves_v1_and_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            rev_dir = Path(tmp) / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")
            if (rev_dir / "corrected_labels").is_dir():
                shutil.rmtree(rev_dir / "corrected_labels")

            store = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir)
            sample = store.list_queue(queue_type="evaluation_val")[0]
            res = save_polygon_correction(
                s1b.EXTRACTED_DIR,
                rev_dir,
                {
                    "image": sample["image"],
                    "reviewer_id": "author_a",
                    "rationale": "Test v1",
                    "polygons": [{"class_id": 0, "points": [[0.1, 0.1], [0.3, 0.1], [0.3, 0.3]]}],
                },
            )
            v1_path = rev_dir / res["correction"]["overlay_file"]
            # Simulate legacy CRLF write on v1
            lf_bytes = v1_path.read_bytes()
            v1_path.write_bytes(lf_bytes.replace(b"\n", b"\r\n"))
            v1_crlf_sha = hashlib.sha256(v1_path.read_bytes()).hexdigest()
            self.assertNotEqual(v1_crlf_sha, res["correction"]["polygons_sha256"])

            v2_res = regenerate_lf_v2_from_v1(rev_dir, sample["image"])
            # v1 untouched, v2 exact LF match, v2 cannot be overwritten
            self.assertEqual(hashlib.sha256(v1_path.read_bytes()).hexdigest(), v1_crlf_sha)
            self.assertEqual(v2_res["v2_disk_sha256"], res["correction"]["polygons_sha256"])
            self.assertEqual(v2_res["v2"]["tile_version"], 2)
            with self.assertRaises(ValueError):
                regenerate_lf_v2_from_v1(rev_dir, sample["image"])

    def test_02_authenticated_reviewer_sessions_and_stale_version_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            rev_dir = Path(tmp) / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")
            if (rev_dir / "corrected_labels").is_dir():
                shutil.rmtree(rev_dir / "corrected_labels")

            store = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir, require_auth=True)
            store.auth.register_account("alice", "pass-alice-1")
            store.auth.register_account("bob", "pass-bob-2")
            sample = store.list_queue(queue_type="evaluation_val")[0]

            # Unauthenticated request rejected
            with self.assertRaisesRegex(ValueError, "Authenticated reviewer session required"):
                store.record_decision({"image": sample["image"], "decision": "approved", "reviewer_id": "bob"})

            alice_tok = store.auth.login("alice", "pass-alice-1")["token"]
            bob_tok = store.auth.login("bob", "pass-bob-2")["token"]

            # Session identity mismatch rejected
            with self.assertRaisesRegex(ValueError, "Session identity mismatch"):
                store.save_correction(
                    {
                        "image": sample["image"],
                        "reviewer_id": "bob",
                        "rationale": "spoof attempt",
                        "polygons": [{"class_id": 0, "points": [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2]]}],
                    },
                    session_token=alice_tok,
                )

            c1 = store.save_correction(
                {
                    "image": sample["image"],
                    "rationale": "v1 correction",
                    "polygons": [{"class_id": 0, "points": [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2]]}],
                },
                session_token=alice_tok,
            )
            c2 = store.save_correction(
                {
                    "image": sample["image"],
                    "rationale": "v2 correction",
                    "polygons": [{"class_id": 0, "points": [[0.1, 0.1], [0.4, 0.1], [0.4, 0.4]]}],
                },
                session_token=alice_tok,
            )

            # Author alice cannot self-approve v2
            with self.assertRaisesRegex(ValueError, "Independent review violation"):
                store.record_decision(
                    {
                        "image": sample["image"],
                        "source_id": sample["source_id"],
                        "region_group": sample["region_group"],
                        "proposed_split": sample["proposed_split"],
                        "decision": "corrected_and_approved",
                        "allow_update": True,
                        "expected_tile_version": 2,
                    },
                    session_token=alice_tok,
                )

            # Stale v1 approval by bob rejected
            with self.assertRaisesRegex(ValueError, "Stale correction version rejected"):
                store.record_decision(
                    {
                        "image": sample["image"],
                        "source_id": sample["source_id"],
                        "region_group": sample["region_group"],
                        "proposed_split": sample["proposed_split"],
                        "decision": "corrected_and_approved",
                        "allow_update": True,
                        "expected_tile_version": 1,
                    },
                    session_token=bob_tok,
                )

            # Valid v2 approval by independent authenticated bob succeeds
            ok = store.record_decision(
                {
                    "image": sample["image"],
                    "source_id": sample["source_id"],
                    "region_group": sample["region_group"],
                    "proposed_split": sample["proposed_split"],
                    "decision": "corrected_and_approved",
                    "allow_update": True,
                    "expected_tile_version": 2,
                    "expected_polygons_sha256": c2["correction"]["polygons_sha256"],
                    "comments": "Verified v2 independently",
                },
                session_token=bob_tok,
            )
            self.assertEqual(ok["decision"]["decision"], "corrected_and_approved")
            self.assertEqual(ok["decision"]["reviewer_id"], "bob")

    def test_03_no_change_adjudication_and_approved_no_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            rev_dir = tmp_path / "review"
            shutil.copytree(s1c.REVIEW_DIR, rev_dir)
            (rev_dir / "review_decisions.csv").write_text(
                ",".join(s1c.REVIEW_DECISION_FIELDS) + "\n", encoding="utf-8"
            )
            (rev_dir / "annotation_corrections.json").write_text("[]", encoding="utf-8")

            store = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=rev_dir)
            store.auth.register_account("reviewer_a", "pass-a-123")
            store.auth.register_account("reviewer_b", "pass-b-456")
            tok_a = store.auth.login("reviewer_a", "pass-a-123")["token"]
            tok_b = store.auth.login("reviewer_b", "pass-b-456")["token"]

            sample = store.list_queue(queue_type="evaluation_test")[0]
            adj = store.save_no_change_adjudication(
                {
                    "image": sample["image"],
                    "rationale": "Inspected all crater rims; no missing boulders found.",
                },
                session_token=tok_a,
            )
            self.assertEqual(adj["record_type"], "no_change_adjudication")
            self.assertEqual(len(adj["original_label_sha256"]), 64)

            # Pending no_change_adjudication without independent confirmation is not counted as approved
            prog_pending = s1c.compute_review_progress(rev_dir, extracted_root=s1b.EXTRACTED_DIR)
            self.assertEqual(prog_pending["approved"], 0)

            conf = store.confirm_no_change_adjudication(
                {
                    "image": sample["image"],
                    "source_id": sample["source_id"],
                    "region_group": sample["region_group"],
                    "proposed_split": sample["proposed_split"],
                    "comments": "Confirmed no-change adjudication",
                },
                session_token=tok_b,
            )
            self.assertEqual(conf["decision"]["decision"]["decision"], "approved_no_change")
            self.assertEqual(conf["decision"]["progress"]["approved"], 1)

            prog_done = s1c.compute_review_progress(rev_dir, extracted_root=s1b.EXTRACTED_DIR)
            self.assertEqual(prog_done["approved"], 1)

    def test_04_g0_readiness_rejects_pending_no_change_and_accepts_confirmed(self):
        from ml.training.stage02a_audit import verify_g0_independently

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            manifests = repo / "scientific_data/manifests"
            meta = repo / "scientific_data/metadata"
            review = manifests / "review"
            extracted = repo / "scientific_data/extracted/bouldering2024"
            shutil.copytree(s1c.MANIFEST_DIR, manifests, ignore=shutil.ignore_patterns("review"))
            shutil.copytree(s1c.REVIEW_DIR, review)
            shutil.copytree(s1c.META_DIR, meta)

            # Copy only the queued evaluation images/labels into temporary extracted dir
            store_q = ReviewStore(extracted_root=s1b.EXTRACTED_DIR, review_dir=review, require_auth=False)
            eval_items = store_q.list_queue(queue_type="evaluation_val") + store_q.list_queue(queue_type="evaluation_test")
            for item in eval_items:
                for rel in (item["image"], item["label"]):
                    dst = extracted / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(s1b.EXTRACTED_DIR / rel, dst)

            # Target one evaluation tile with an unconfirmed no_change_adjudication + spoofed approved_no_change row
            target = eval_items[0]
            store = ReviewStore(extracted_root=extracted, review_dir=review)
            store.auth.register_account("author_nc", "pass-nc-1")
            store.auth.register_account("confirmer_nc", "pass-nc-2")
            tok_a = store.auth.login("author_nc", "pass-nc-1")["token"]
            tok_b = store.auth.login("confirmer_nc", "pass-nc-2")["token"]

            store.save_no_change_adjudication(
                {"image": target["image"], "rationale": "No missing boulders"},
                session_token=tok_a,
            )
            # Even if review_decisions.csv has approved_no_change without confirmation record, G0 check 7 must fail
            with (review / "review_decisions.csv").open("a", encoding="utf-8") as f:
                f.write(
                    f"{target['image']},{target['source_id']},{target['region_group']},"
                    f"{target['proposed_split']},approved_no_change,False,False,False,"
                    f"author_nc,2099-01-01T00:00:00Z,unconfirmed\n"
                )
            exp_pending = s1c.build_experiment_manifest(manifests, review, extracted_root=extracted)
            self.assertFalse(exp_pending["shared_evaluation"]["approved_for_evaluation"])
            res_pending = verify_g0_independently(repo)
            self.assertFalse(res_pending["checks"]["7_evaluation_labels_human_approved"]["passed"])

            # Now independently confirm via confirmer_nc -> Check 7 passes
            store.confirm_no_change_adjudication(
                {
                    "image": target["image"],
                    "source_id": target["source_id"],
                    "region_group": target["region_group"],
                    "proposed_split": target["proposed_split"],
                    "comments": "Independently confirmed",
                },
                session_token=tok_b,
            )
            exp_confirmed = s1c.build_experiment_manifest(manifests, review, extracted_root=extracted)
            self.assertTrue(exp_confirmed["shared_evaluation"]["approved_for_evaluation"])
            res_confirmed = verify_g0_independently(repo)
            self.assertTrue(res_confirmed["checks"]["7_evaluation_labels_human_approved"]["passed"])


if __name__ == "__main__":
    unittest.main()
