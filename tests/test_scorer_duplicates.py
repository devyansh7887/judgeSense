"""Duplicate pair_ids in a predictions file must be reported, not silently dropped."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

_spec = importlib.util.spec_from_file_location(
    "judgesense_score", ROOT / "scripts" / "judgesense_score.py"
)
scorer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scorer)


def test_duplicate_pair_id_is_reported_in_text_and_json(tmp_path, monkeypatch, capsys):
    bench = scorer._load_benchmark()
    pid = next(p for p, r in bench.items() if r["_task"] == "factuality")
    preds = tmp_path / "preds.jsonl"
    out_json = tmp_path / "out.json"
    rows = [
        {"pair_id": pid, "decision_a": "YES", "decision_b": "YES"},
        {"pair_id": pid, "decision_a": "NO", "decision_b": "YES"},
    ]
    preds.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")

    monkeypatch.setattr(
        sys,
        "argv",
        ["judgesense_score.py", str(preds), "--task", "factuality",
         "--bootstrap", "50", "--json", str(out_json)],
    )
    assert scorer.main() == 0

    captured = capsys.readouterr()
    assert "1 duplicate prediction(s)" in captured.out

    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["duplicate_pair_ids"] == 1
    assert payload["tasks"]["factuality"]["n_rows"] == 1
    assert payload["tasks"]["factuality"]["jss"] == 1.0


def test_no_duplicates_reports_zero_and_no_warning(tmp_path, monkeypatch, capsys):
    bench = scorer._load_benchmark()
    pid = next(p for p, r in bench.items() if r["_task"] == "factuality")
    preds = tmp_path / "preds.jsonl"
    out_json = tmp_path / "out.json"
    preds.write_text(
        json.dumps({"pair_id": pid, "decision_a": "YES", "decision_b": "YES"}),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        sys,
        "argv",
        ["judgesense_score.py", str(preds), "--task", "factuality",
         "--bootstrap", "50", "--json", str(out_json)],
    )
    assert scorer.main() == 0

    captured = capsys.readouterr()
    assert "duplicate prediction" not in captured.out
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["duplicate_pair_ids"] == 0


def test_padded_pair_id_matches_and_keeps_first_prediction(tmp_path):
    bench = scorer._load_benchmark()
    pid = next(p for p, r in bench.items() if r["_task"] == "factuality")
    preds = tmp_path / "preds.jsonl"
    rows = [
        {"pair_id": f" {pid} ", "decision_a": "YES", "decision_b": "YES"},
        {"pair_id": pid, "decision_a": "NO", "decision_b": "YES"},
        {"pair_id": "   ", "decision_a": "YES", "decision_b": "YES"},
    ]
    preds.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")

    result = scorer.score(preds, n_bootstrap=50)
    assert result["unknown_pair_ids"] == 0
    assert result["duplicate_pair_ids"] == 1
    assert result["missing_pair_ids"] == 1
    assert result["tasks"]["factuality"]["n_rows"] == 1
    assert result["tasks"]["factuality"]["jss"] == 1.0
