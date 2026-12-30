"""Read the synthetic validation obligations from the checking run's captured policy."""
from __future__ import annotations

from dataclasses import dataclass

from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.evidence import SourceRef
from layauto_v2.domain.geometry import mapping, sequence, text
from .publication import BaselineSnapshot
from .validation_result import CORE_LOCAL_CHECKS, EXTERNAL_CHECKS, LOCAL_CHECKS

REPORTS = ('human_report', 'machine_report')


@dataclass(frozen=True)
class ValidationProfile:
    source: SourceRef
    required: tuple[str, ...]
    deferred: tuple[str, ...]
    obligations: dict[str, FrozenMap]
    fixture_oracle_required: bool = True
    mandatory_rules_check_id: str = 'all_mandatory_toy_rules'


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
        field = 'schema_version'
        version = text(policy[field])
        if version not in ('w003-validation-policy/1', 'layauto-validation-policy/1'):
            raise ValueError(f'unsupported policy value for {field}')
        expected = {
            'normal_terminal_disposition': 'requires_review',
            'required_execution_error_disposition': 'reject',
            'required_violation_disposition': 'reject',
            'deferred_coverage': 'none', 'deferred_is_pass': False, 'production_acceptance': False,
        }
        for field, value in expected.items():
            if type(policy[field]) is not type(value) or policy[field] != value:
                raise ValueError(f'unsupported policy value for {field}')
        field = 'required'
        required = tuple(text(key) for key in sequence(policy[field]))
        if len(required) != len(set(required)):
            raise ValueError('duplicate required check in validation policy')
        if version == 'w003-validation-policy/1':
            if set(required) != set(LOCAL_CHECKS + REPORTS):
                raise ValueError('unsupported required checks for the W003 synthetic profile')
            fixture_oracle_required = True
            rules_check_id = 'all_mandatory_toy_rules'
        else:
            field = 'fixture_oracle_required'
            oracle_flag = policy[field]
            if type(oracle_flag) is not bool:
                raise ValueError('fixture_oracle_required must be boolean')
            fixture_oracle_required = oracle_flag
            rules_check_id = 'all_mandatory_rules'
            expected_req = set(CORE_LOCAL_CHECKS) | {rules_check_id} | set(REPORTS)
            if fixture_oracle_required:
                expected_req.add('fixture_oracle')
            field = 'required'
            if set(required) != expected_req:
                raise ValueError('unsupported required checks for layauto-validation-policy/1')
        field = 'deferred'
        deferred = tuple(text(key) for key in sequence(policy[field]))
        if len(deferred) != len(set(deferred)) or set(deferred) != set(EXTERNAL_CHECKS):
            raise ValueError('deferred checks differ from the supported external obligations')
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
    return ValidationProfile(
        source,
        tuple(key for key in required if key not in REPORTS),
        deferred,
        obligations,
        fixture_oracle_required=fixture_oracle_required,
        mandatory_rules_check_id=rules_check_id,
    )
