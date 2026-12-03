"""Immutable Stage 6 export receipts shared with downstream readers."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from typing import Literal

from .publication import ContentRef


class ExportError(Exception):
    """Located refusal or publication failure; the existing run stays closed."""

    def __init__(self, code: str, location: str, message: str) -> None:
        self.reason = message
        self.code = code
        self.location = location
        self.closure_ref: ContentRef | None = None
        self.stage_failure_ref: ContentRef | None = None
        self.run_record_ref: ContentRef | None = None
        self.final_snapshot_ref: ContentRef | None = None
        super().__init__(f'{code} at {location}: {message}')


def ref_value(ref: ContentRef) -> dict[str, str]:
    return {'kind': ref.kind, 'run_id': ref.run_id, 'digest': ref.digest}


ArtifactType = Literal['gds', 'cdl', 'json']
PATH_TOKEN = re.compile(r'[A-Za-z0-9_-]+')
OBJECT_NAME = re.compile(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*')


@dataclass(frozen=True, slots=True)
class ArtifactObject:
    type: ArtifactType
    uri: str  # POSIX path relative to the captured site file's parent
    size_bytes: int
    actual_byte_sha256: str
    required: bool = True


@dataclass(frozen=True, slots=True)
class ArtifactManifest:
    run_id: str
    final_snapshot_ref: ContentRef
    ordered_commit_ids: tuple[ContentRef, ...]
    objects: tuple[ArtifactObject, ...]
    uri: str
    run_record_ref: ContentRef
    export_attempt_id: str
    schema_version: str = 'layauto-artifact-manifest/1'
    marker_meaning: str = 'complete_addressable_export_set'
    durability_profile: str = 'local_filesystem_best_effort'

    @property
    def kind(self) -> Literal['manifest']:
        return 'manifest'

    def __post_init__(self) -> None:
        if (self.schema_version != 'layauto-artifact-manifest/1'
                or self.durability_profile != 'local_filesystem_best_effort'
                or self.marker_meaning != 'complete_addressable_export_set'):
            raise ValueError('unsupported manifest schema or publication capability')
        if (self.run_record_ref.kind != 'run_record' or self.run_record_ref.run_id != self.run_id
                or self.final_snapshot_ref.kind != 'snapshot' or self.ordered_commit_ids != ()):
            raise ValueError('invalid closed-run, final snapshot or ECO chain')
        directory, sep, name = self.uri.rpartition('/')
        parts = directory.split('/')
        if (not sep or name != 'manifest.json' or len(parts) != 4
                or not all(PATH_TOKEN.fullmatch(part) for part in parts)
                or parts[1:] != [self.run_id, self.final_snapshot_ref.digest, self.export_attempt_id]):
            raise ValueError('manifest URI differs from the versioned export path')
        if (type(self.objects) is not tuple or len(self.objects) != 3
                or {obj.type for obj in self.objects} != {'gds', 'cdl', 'json'}
                or len({obj.uri for obj in self.objects}) != 3):
            raise ValueError('manifest requires three distinct core objects')
        for obj in self.objects:
            parent, _, filename = obj.uri.rpartition('/')
            if (parent != directory or not OBJECT_NAME.fullmatch(filename) or filename == name
                    or obj.required is not True or type(obj.size_bytes) is not int or obj.size_bytes < 0
                    or not re.fullmatch('[0-9a-f]{64}', obj.actual_byte_sha256)):
                raise ValueError('invalid required artifact URI, size or SHA-256')

    def to_bytes(self) -> bytes:
        return json.dumps(asdict(self), sort_keys=True, separators=(',', ':'),
                          ensure_ascii=False, allow_nan=False).encode('utf-8')

    @classmethod
    def from_bytes(cls, data: bytes) -> ArtifactManifest:
        """Read this version's canonical UTF-8 wire and restore typed references."""
        try:
            wire = json.loads(data)
            if not isinstance(wire, dict) or wire.get('schema_version') != 'layauto-artifact-manifest/1':
                raise ValueError('unsupported manifest schema')
            manifest = cls(**{
                **wire,
                'run_record_ref': ContentRef(**wire['run_record_ref']),
                'final_snapshot_ref': ContentRef(**wire['final_snapshot_ref']),
                'ordered_commit_ids': tuple(ContentRef(**ref) for ref in wire['ordered_commit_ids']),
                'objects': tuple(ArtifactObject(**row) for row in wire['objects']),
            })
            if manifest.to_bytes() != data:
                raise ValueError('noncanonical artifact manifest')
            return manifest
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError('malformed artifact manifest') from exc
