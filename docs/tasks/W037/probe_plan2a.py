"""W037 A2 Plan 2A probe: pure Python 3.13 stdlib + pure-Python PyYAML (no C ext, no third-party deps).

Run under an empty environment with isolated interpreter mode:
    env -i /path/to/python3.13 -IB docs/tasks/W037/probe_plan2a.py <repo_root> <pure_yaml_vendor_dir>
"""
from __future__ import annotations

import ast
import importlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

FORBIDDEN = ("_yaml", "numpy", "matplotlib", "gdstk", "klayout", "plotly", "pytest")


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit("usage: probe_plan2a.py <repo_root> <pure_yaml_vendor_dir>")
    assert sys.flags.isolated, "must run with -I (isolated mode)"
    repo_root = Path(sys.argv[1]).resolve()
    vendor_dir = Path(sys.argv[2]).resolve()

    sys.path.insert(0, str(vendor_dir))
    sys.path.insert(1, str(repo_root))

    absent = []
    for mod in FORBIDDEN:
        try:
            importlib.import_module(mod)
        except ModuleNotFoundError:
            absent.append(mod)
        else:
            raise AssertionError(f"forbidden module unexpectedly importable: {mod}")

    import yaml

    yaml_file = Path(yaml.__file__).resolve()
    assert yaml_file.is_relative_to(vendor_dir), yaml_file
    assert getattr(yaml, "__with_libyaml__", None) is False, getattr(yaml, "__with_libyaml__", None)
    assert "_yaml" not in sys.modules

    pkg_root = repo_root / "layauto_v2"
    active_modules = []
    placeholder_modules = []
    for path in sorted(pkg_root.rglob("*.py")):
        rel = path.relative_to(repo_root).with_suffix("")
        parts = list(rel.parts)
        mod_name = ".".join(parts[:-1]) if parts[-1] == "__init__" else ".".join(parts)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        body = tree.body
        is_doc_only = (
            len(body) == 0
            or (
                len(body) == 1
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            )
        )
        mod = importlib.import_module(mod_name)
        assert mod.__file__ is not None and Path(mod.__file__).resolve().is_relative_to(pkg_root)
        if is_doc_only and path.name != "__init__.py":
            placeholder_modules.append(mod_name)
        else:
            active_modules.append(mod_name)

    for mod in FORBIDDEN:
        assert mod not in sys.modules, f"forbidden module loaded after import scan: {mod}"

    from layauto_v2.analysis import AnalysisRequest, analyze_cell
    from layauto_v2.importers import read_inputs

    parsed = read_inputs(repo_root / "tests/fixtures/w003_m1/site_config.yaml")
    assert parsed.status == "success", parsed.issues
    assert parsed.value is not None

    no_body_manifest = repo_root / "docs/tasks/W015/evidence/candidate-input/analysis.json"
    res_no_body = analyze_cell(AnalysisRequest(no_body_manifest))
    assert res_no_body.request_status == "completed", res_no_body.findings
    assert res_no_body.external_body.status == "not_selected"
    assert res_no_body.local is not None

    sys.path.append(str(repo_root / "tests/support"))
    sys.path.append(str(repo_root / "tests/contracts"))
    from analysis_inputs import materialize
    from docs.tasks.W031.example import generate as w031_generate
    from w005_cases import copy_input

    with TemporaryDirectory(prefix="w037-plan2a-") as tmp:
        tmp_path = Path(tmp)
        body_root = copy_input(tmp_path / "analysis-body")
        materialize(body_root, body=True)
        res_with_body = analyze_cell(AnalysisRequest(body_root / "analysis.json"))
        assert res_with_body.request_status == "completed", res_with_body.findings
        assert res_with_body.external_body.status == "evaluated"
        assert res_with_body.external_body.value is not None
        assert len(res_with_body.external_body.value["paths"]) == 2

        w031_out = w031_generate(
            tmp_path / "w031-runs",
            cases=("normal",),
            records=tmp_path / "w031-records",
        )
        normal = w031_out["normal"]
        assert normal["lifecycle_status"] == "terminal", normal
        assert normal["deployment_disposition"] == "requires_review", normal
        assert normal["run_record"]["status"] == "no_change", normal
        assert normal["snapshot"]["version"] == 0, normal
        assert normal["eco_commits"] == [], normal
        assert normal["validation"]["counts"] == {"pass": 6, "deferred": 5}, normal
        assert normal["reporting"]["execution_status"] == "pass", normal
        assert [r["status"] for r in normal["reporting"]["files"]] == ["written", "written"], normal

    for mod in FORBIDDEN:
        assert mod not in sys.modules, f"forbidden module loaded during execution: {mod}"

    summary = {
        "python_version": sys.version,
        "isolated_flag": sys.flags.isolated,
        "yaml_version": getattr(yaml, "__version__", None),
        "yaml_with_libyaml": yaml.__with_libyaml__,
        "forbidden_absent": absent,
        "imported_active_modules": len(active_modules),
        "imported_placeholder_modules": len(placeholder_modules),
        "imported_total_modules": len(active_modules) + len(placeholder_modules),
        "read_inputs": {
            "status": parsed.status,
            "sources_count": len(parsed.sources),
            "completed_records": len(parsed.completed),
        },
        "analyze_cell_without_body": {
            "request_status": res_no_body.request_status,
            "external_body_status": res_no_body.external_body.status,
            "captures_count": len(res_no_body.captures),
            "findings_count": len(res_no_body.findings),
            "source_comparison": res_no_body.source_comparison,
        },
        "analyze_cell_with_body": {
            "request_status": res_with_body.request_status,
            "external_body_status": res_with_body.external_body.status,
            "captures_count": len(res_with_body.captures),
            "findings_count": len(res_with_body.findings),
            "body_paths_count": len(res_with_body.external_body.value["paths"]),
            "source_comparison": res_with_body.source_comparison,
        },
        "w031_normal_stage1_to_6": {
            "lifecycle_status": normal["lifecycle_status"],
            "deployment_disposition": normal["deployment_disposition"],
            "closure_kind": normal["closure_kind"],
            "head_status": normal["head_status"],
            "run_record_status": normal["run_record"]["status"],
            "snapshot_version": normal["snapshot"]["version"],
            "eco_commits": normal["eco_commits"],
            "validation_disposition": normal["validation"]["disposition"],
            "validation_counts": normal["validation"]["counts"],
            "validation_deferred": normal["validation"]["deferred"],
            "reporting_execution_status": normal["reporting"]["execution_status"],
            "report_statuses": [r["status"] for r in normal["reporting"]["files"]],
        },
    }
    print(json.dumps(summary, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
