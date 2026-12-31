"""Freeze the bound export policy and serialize the three core artifacts."""
from __future__ import annotations

from pathlib import Path
from typing import cast

from layauto_v2.domain.artifacts import OBJECT_NAME, PATH_TOKEN, ArtifactManifest, ArtifactType, ExportError
from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.geometry import mapping, sequence, text
from layauto_v2.domain.publication import BaselineSnapshot, ContentRef, Stage5RunRecord

from .cdl import encode_cdl
from .facts import at
from .gds import encode_gds
from .json import encode_layout
from .store import publish_set


def _token(value: str, location: str) -> str:
    if not isinstance(value, str) or not PATH_TOKEN.fullmatch(value):
        raise ExportError('InvalidPathToken', location, 'expected an ASCII path token')
    return value


def _paths(policy: FrozenMap, site: FrozenMap) -> tuple[str, tuple[tuple[ArtifactType, str], ...]]:
    source = '/policies/export_policy'
    with at(source):
        directory = _token(text(policy['output_directory']), source + '/output_directory')
        prefix = directory + '/{run_id}/{snapshot_id}/{export_attempt_id}/'
        if policy['schema_version'] not in ('w003-export-policy/1', 'layauto-export-policy/1'):
            raise ExportError('UnsupportedExportPolicy', source + '/schema_version', 'unsupported bound policy')
        is_legacy_policy = policy['schema_version'] == 'w003-export-policy/1'
        supported: dict[str, object] = {
            'relative_path_base': 'site_config.yaml parent',
            'object_path_template': prefix + '{name}', 'manifest_path_template': prefix + 'manifest.json',
            'overwrite': 'reject_existing_final_objects', 'optional_artifacts': (),
            'rounding': 'forbidden',
        }
        if is_legacy_policy:
            supported.update({
                'path_token_policy': 'ASCII [A-Za-z0-9_-]+ opaque identifiers; name from required_artifacts; reject traversal or preexisting final object',
                'publish': 'complete immutable required core set then manifest; staging is not a manifest',
                'hash': 'SHA-256 over actual written bytes, distinct from semantic comparison',
                'representability': 'each coordinate divided by chosen tick must be integer and in signed 32-bit range',
            })
        else:
            for prose_key in ('path_token_policy', 'publish', 'hash', 'representability'):
                if type(policy.get(prose_key)) is not str or not str(policy.get(prose_key)).strip():
                    raise ExportError('UnsupportedExportPolicy', source + '/' + prose_key, 'unsupported bound policy')
        for key, expected in supported.items():
            if policy[key] != expected:
                raise ExportError('UnsupportedExportPolicy', source + '/' + key, 'unsupported bound policy')
        artifacts = []
        for index, item in enumerate(sequence(policy['required_artifacts'])):
            location = f'{source}/required_artifacts/{index}'
            with at(location):
                row = mapping(item)
                kind, name = text(row['kind']), text(row['name'])
                if kind not in ('gds', 'cdl', 'json'):
                    raise ExportError('UnsupportedExportPolicy', location + '/kind', kind)
                if not OBJECT_NAME.fullmatch(name) or name == 'manifest.json':
                    raise ExportError('InvalidPathToken', location + '/name', name)
                artifacts.append((cast(ArtifactType, kind), name))
    names = tuple(name for _, name in artifacts)
    if (len(artifacts) != 3 or len(set(names)) != 3
            or {kind for kind, _ in artifacts} != {'gds', 'cdl', 'json'}):
        raise ExportError('UnsupportedExportPolicy', source + '/required_artifacts', 'expected three unique core files')
    with at('/config/outputs'):
        outputs = mapping(site['outputs'])
        if directory != outputs['directory'] or names != outputs['core']:
            raise ExportError('OutputPolicyMismatch', '/config/outputs', 'site and policy paths differ')
    return directory, tuple(artifacts)


def export_snapshot(site_parent: Path, export_attempt_id: str, snapshot: BaselineSnapshot,
                    record: Stage5RunRecord, closure_ref: ContentRef, record_ref: ContentRef,
                    inputs: FrozenMap, lifecycle: FrozenMap) -> ArtifactManifest:
    with at('/checkpoint/ready_value'):
        policy = mapping(mapping(inputs['policies'])['export_policy'])
        site, tech = mapping(inputs['config']), mapping(inputs['tech'])
        formats = mapping(tech['formats'])
    root, names = _paths(policy, site)
    run_id = _token(record.run_id, 'run_id')
    attempt_id = _token(export_attempt_id, 'export_attempt_id')
    directory = Path(root, run_id, record.final_snapshot_ref.digest, attempt_id)
    payloads = {
        'gds': encode_gds(snapshot, formats, policy),
        'cdl': encode_cdl(snapshot, tech, policy),
        'json': encode_layout(snapshot, record, closure_ref, record_ref, lifecycle),
    }
    return publish_set(site_parent, directory, attempt_id, record, record_ref,
                       tuple((kind, name, payloads[kind]) for kind, name in names))
