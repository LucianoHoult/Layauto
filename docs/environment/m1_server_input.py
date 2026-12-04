"""Read a user-supplied M1 site or analysis manifest and print its diagnostic summary."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

from layauto_v2.analysis import AnalysisRequest, analyze_cell
from layauto_v2.importers import read_inputs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('entry', choices=['site', 'cell'])
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args()
    manifest = args.manifest.absolute()
    if args.entry == 'site':
        parsed = read_inputs(manifest)
        summary = {'entry': 'read_inputs', 'status': parsed.status, 'files_read': len(parsed.sources),
                   'issues': [asdict(item) for item in parsed.issues]}
        completed = parsed.status == 'success'
    else:
        result = analyze_cell(AnalysisRequest(manifest))
        summary = {'entry': 'analyze_cell', 'status': result.request_status, 'files_read': len(result.captures),
                   'source_comparison': result.source_comparison, 'external_body': result.external_body.status,
                   'parent_global': result.parent_global, 'missing_context': result.missing_context,
                   'issues': [asdict(item) for item in result.findings]}
        completed = result.request_status == 'completed'
    print(json.dumps(summary, indent=2, ensure_ascii=True))
    return 0 if completed else 2


if __name__ == '__main__':
    raise SystemExit(main())
