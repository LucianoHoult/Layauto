"""Read the synthetic validation obligations from the checking run's captured policy."""
from __future__ import annotations

from dataclasses import dataclass

from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.evidence import SourceRef
from layauto_v2.domain.geometry import mapping, sequence, text
from .publication import BaselineSnapshot
from .validation_result import EXTERNAL_CHECKS, LOCAL_CHECKS

REPORTS = ('human_report', 'machine_report')


@dataclass(frozen=True)
class ValidationProfile:
    source: SourceRef
    required: tuple[str, ...]
    deferred: tuple[str, ...]
    obligations: dict[str, FrozenMap]


class FrozenPolicyError(ValueError):
    def __init__(self, location: str, reason: str) -> None:
        self.location = location
        super().__init__(reason)


def frozen_policy_ref(inputs: FrozenMap, snapshot: BaselineSnapshot) -> SourceRef:
    uri = text(mapping(inputs['config'])['validation_policy_ref'])
    return SourceRef(uri, text(mapping(snapshot.binding['sources'])[uri]))


def read_profile(inputs: FrozenMap, snapshot: BaselineSnapshot) -> ValidationProfile:
    field = 'validation_policy'
    try:
        policy = mapping(mapping(inputs['policies'])[field])
        source = frozen_policy_ref(inputs, snapshot)
        expected = {'schema_version': 'w003-validation-policy/1',
                    'normal_terminal_disposition': 'requires_review',
                    'required_execution_error_disposition': 'reject',
                    'required_violation_disposition': 'reject',
                    'deferred_coverage': 'none', 'deferred_is_pass': False, 'production_acceptance': False}
        for field, value in expected.items():
            if type(policy[field]) is not type(value) or policy[field] != value:
                raise ValueError(f'unsupported policy value for {field}')
        field = 'required'
        required = tuple(text(key) for key in sequence(policy[field]))
        if len(required) != len(set(required)) or set(required) != set(LOCAL_CHECKS + REPORTS):
            raise ValueError('unsupported required checks for the W003 synthetic profile')
        field = 'deferred'
        deferred = tuple(text(key) for key in sequence(policy[field]))
        if len(deferred) != len(set(deferred)) or set(deferred) != set(EXTERNAL_CHECKS):
            raise ValueError('deferred checks differ from the supported W003 external obligations')
        field = 'check_obligations'
        obligations: dict[str, FrozenMap] = {}
        for value in sequence(policy[field]):
            row = mapping(value)
            name = text(row['check_id'])
            if name in obligations:
                raise ValueError(f'duplicate obligation {name}')
            text(row['expected_proof'])
            obligations[name] = row
        if {name for name, row in obligations.items() if row.get('status') == 'deferred'} != set(deferred):
            raise ValueError('deferred checks differ from declared obligations')
    except (ValueError, KeyError) as exc:
        raise FrozenPolicyError(f'/policies/validation_policy/{field}', str(exc)) from exc
    return ValidationProfile(source, tuple(key for key in required if key not in REPORTS), deferred, obligations)
