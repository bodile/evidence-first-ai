import json

from evidence_first.cli import compare, run


def test_run_summary_pins_one_complete_generation(tmp_path):
    output = tmp_path / "demo"
    assert run(output, "all") == 0
    summary = output / "run-summary.json"
    first = json.loads(summary.read_text())
    first_copy = tmp_path / "first.json"
    first_copy.write_bytes(summary.read_bytes())
    original_data = output / first["artifacts"]["task_results"]
    assert len(json.loads(original_data.read_text())) == first["metrics"]["all"]["tasks"] == 48
    assert (output / first["artifacts"]["index"]).is_file()
    assert len(json.loads((output / first["artifacts"]["demo_cases"]).read_text())) == 4

    assert run(output, "all") == 0
    second = json.loads(summary.read_text())
    assert first["artifacts"] != second["artifacts"]
    assert original_data.is_file()
    assert compare(first_copy, summary) == 0
