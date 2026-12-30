"""Generic layauto-*/1 schemas and cross-field validators (coexisting with legacy w003/w004)."""
from __future__ import annotations

from fractions import Fraction

from layauto_v2.domain.codec import FrozenMap, Value, rational
from layauto_v2.domain.profile_dialects import (
    CDL_ALL_AXES, GLOBAL_MAX_JSON_DEPTH, GLOBAL_MAX_RECORDS, GLOBAL_MAX_TEXT_BYTES,
    SD_SPLIT_AXES, SUPPORTED_CDL_DIALECTS, SUPPORTED_UNIT_CONTRACTS,
)
from layauto_v2.domain.validation_result import CORE_LOCAL_CHECKS, EXTERNAL_CHECKS

GENERIC_OWNER_VERSION = 'layauto-tech-owner/1'
_REPORTS = ('human_report', 'machine_report')
_CORE_REQUIRED_AXES = frozenset({'fins_per_finger', 'finger_count', 'multiplicity', 'channel_length', 'fin_width'})
_SUPPORTED_OPERATORS = frozenset({
    'rectangle_set_difference/1', 'same_layer_contact/1', 'cross_layer_contact/1',
    'terminal_split/1', 'body_context/2', 'spacing/1', 'lifecycle/1',
})


def build_generic_schemas(primitives: dict[str, object]) -> dict[str, object]:
    """Construct closed schemas for layauto-*/1 document kinds using schema.py primitives."""
    from . import schema as s

    def exact_nm_value(value: Value, path: str) -> None:
        if type(value) is int:
            return
        s.exact(value, path)

    def positive_nm(value: Value, path: str) -> None:
        exact_nm_value(value, path)
        val = Fraction(value) if type(value) is int else rational(value)
        if val <= 0:
            raise s.SchemaError(path, 'expected positive exact length in nm')

    def nonnegative_nm(value: Value, path: str) -> None:
        exact_nm_value(value, path)
        val = Fraction(value) if type(value) is int else rational(value)
        if val < 0:
            raise s.SchemaError(path, 'expected nonnegative exact length in nm')

    def zero_nm(value: Value, path: str) -> None:
        exact_nm_value(value, path)
        val = Fraction(value) if type(value) is int else rational(value)
        if val != 0:
            raise s.SchemaError(path, 'annotation_match_tolerance_nm must be exact zero in this capability')

    def exact_bbox(value: Value, path: str) -> None:
        s.array(exact_nm_value, length=4)(value, path)
        assert isinstance(value, tuple)
        coords = tuple(Fraction(v) if type(v) is int else rational(v) for v in value)
        if coords[0] >= coords[2] or coords[1] >= coords[3]:
            raise s.SchemaError(path, 'bbox must have positive area')

    def output_version_check(value: Value, path: str) -> None:
        if value == 'preserve_source':
            return
        s.positive(value, path)

    def terminal_order_check(value: Value, path: str) -> None:
        s.array(s.enum('D', 'G', 'S', 'B'), length=4)(value, path)
        assert isinstance(value, tuple)
        if len(set(value)) != 4:
            raise s.SchemaError(path, 'terminal_order must be a permutation of D, G, S, B')

    def default_param_value(value: Value, path: str) -> None:
        s.text(value, path)

    def prod_tech_check(value: Value, path: str) -> None:
        if value is None:
            return
        s.obj({'name': s.text, 'version': s.text}, {'pdk_ref': s.maybe(s.text)})(value, path)

    owner_ver = s.literal(GENERIC_OWNER_VERSION)
    stream_key_any = s.obj({
        'element': s.enum('BOUNDARY', 'TEXT', 'BOX', 'PATH', 'NODE'),
        'layer': s.natural,
        'datatype': s.natural,
    })

    site_v1 = s.obj({
        'schema_version': s.literal('layauto-site/1'),
        'mode': s.enum('dummy_fixture'),
        'relative_path_base': s.literal('this_file_parent'),
        'inputs': s.obj({key: s.text for key in ('gds', 'source_cdl', 'target_cdl', 'query_header', 'body_context')}),
        'tech_ref': s.text,
        'export_policy_ref': s.text,
        'validation_policy_ref': s.text,
        'limitation_ref': s.text,
        'outputs': s.OUTPUTS,
        'tool': s.obj({key: s.maybe(s.text) for key in ('binary', 'version', 'query_database', 'production_platform')}),
        'note': s.text,
    })

    tech_v1 = s.obj({
        'schema_version': s.literal('layauto-tech-bundle/1'),
        'profile_id': s.text,
        'classification': s.enum('synthetic', 'tool_captured'),
        'production_technology': prod_tech_check,
        'owners': s.obj({name: s.OWNER_REF for name in s.OWNER_KEYS}),
    })

    drawn_v1 = s.obj({
        'schema_version': owner_ver,
        'layers': s.array(s.obj({
            'name': s.text,
            'stream_key': s.obj({'element': s.enum('BOUNDARY'), 'layer': s.natural, 'datatype': s.natural}),
            'purpose': s.text,
            'tier': s.enum('A', 'B', 'C1', 'C2'),
            'role': s.enum('boundary', 'body', 'diffusion', 'gate', 'fin', 'interconnect', 'cut', 'contact', 'via', 'body_contact', 'marker'),
            'lifecycle': s.enum('preserve_drawn', 'frame_static'),
            'edit_policy': s.enum('no_direct_edit', 'fixed_for_this_no_change_capability'),
            'projection_kind': s.enum('none', 'exact_fragment_rectangles'),
            'derived_layer_refs': s.STRINGS,
        }, {
            'cut_target': s.text,
            'effective_geometry_operator': s.text,
            'electrical_connects': s.array(s.text, length=2),
            'contact_predicate': s.text,
            'enclosure_rule': s.text,
        }), nonempty=True),
    })

    derived_v1 = s.obj({
        'schema_version': owner_ver,
        'derived_registry': s.array(s.obj({
            'id': s.text,
            'target_layer': s.text,
            'carries': s.array(s.enum('device_id', 'net_id'), nonempty=True),
            'accepted_geometry_kinds': s.array(s.enum('rectangle'), nonempty=True),
            'quality': s.enum('exact', 'approximate_bbox', 'untrimmed'),
            'annotation_match_tolerance_nm': zero_nm,
            'trim_operator': s.enum('identity', 'cut_effective_intersection', 'recognized_channel_intersection'),
            'conflict_policy': s.enum('reject_ambiguous'),
            'source': s.text,
        }), nonempty=True),
    })

    model_v1 = s.obj({
        'terminal_order': terminal_order_check,
        'parameter_axes': s.dictionary(s.enum(*sorted(CDL_ALL_AXES))),
        'required_parameters': s.STRINGS,
        'default_parameters': s.dictionary(default_param_value),
        'sd_symmetry': s.literal(False),
    }, {
        'optional_parameters': s.STRINGS,
        'allowed_tokens': s.dictionary(s.array(s.text, nonempty=True)),
    })

    physical_v1 = s.obj({
        'schema_version': owner_ver,
        'fin_count_profile': s.obj({
            'id': s.enum('static_fin_crossing/1', 'toy_fin_crossing/1'),
            'fin_representation': s.literal('explicit_static_fin_plus_active_window'),
            'effective_fin_operator': s.text,
            'effective_active_operator': s.text,
            'recognized_channel_operator': s.text,
            'qualification': s.text,
            'count': s.text,
            'finger_count_required': s.literal(1),
            'multiplicity_required': s.literal(1),
            'fin_width_nm': positive_nm,
            'fin_pitch_nm': positive_nm,
            'fin_lower_edge_offset_nm': exact_nm_value,
        }, {'fin_axis': s.enum('x', 'y')}),
        'models': s.dictionary(model_v1),
        'device_extraction_contract': s.obj({
            'id': s.enum('device_terminal_context/1', 'toy_device_terminal_context/2'),
            'cardinality': s.literal('one_to_one'),
            'device_reduction': s.literal('forbidden'),
            'layout_instance_names': s.text,
            'sd_policy': s.text,
            'body_operator': s.text,
            'gate_operator': s.text,
            'mapping_missing_or_ambiguous': s.literal('typed_fail'),
            'body_operator_ref': s.text,
        }, {'sd_split_axis': s.enum(*sorted(SD_SPLIT_AXES))}),
        'body_context_profile': s.obj({
            'id': s.enum('readonly_tapcell_context/1', 'toy_readonly_tapcell_context/2'),
            'operator_ref': s.text,
            'coordinates': s.text,
            'geometry_scope': s.text,
            'source_binding': s.text,
            'types': s.dictionary(s.array(s.text, length=2)),
            'missing_support': s.text,
            'geometry_failure': s.text,
            'unique_matches_required': s.literal(True),
        }),
        'operators': s.dictionary(s.text),
        'capabilities': s.obj({
            'no_change': s.literal(True),
            'resize': s.literal(False),
            'production_matched_body_evidence': s.boolean,
            'production_abutment': s.literal(False),
        }, {'body_complete_for_profile': s.boolean, 'body_complete_for_toy': s.boolean}),
        'required_operator_refs': s.STRINGS,
    })

    gds_cap_v1 = s.obj({
        'id': s.literal('layauto_gds_flat_boundary/1'),
        'stream': s.literal('GDSII'),
        'allowed_versions': s.array(s.positive, nonempty=True),
        'output_version': output_version_check,
        'top': s.literal('one_reachable_flat_cell'),
        'supported_elements': s.array(s.enum('BOUNDARY', 'TEXT'), nonempty=True),
        'text_policy': s.enum('reject', 'passthrough_readonly'),
        'nonrectangle_policy': s.enum('reject', 'passthrough_readonly_nonconductor'),
        'unknown_stream_key_policy': s.enum('reject', 'passthrough_readonly'),
        'handling': s.literal('typed_fail_before_baseline'),
        'comparator': s.text,
    }, {
        'passthrough_stream_keys': s.array(stream_key_any),
        'polygon': s.text,
        'unsupported': s.STRINGS,
    })

    unit_v1 = s.obj({
        'id': s.enum(*sorted(SUPPORTED_UNIT_CONTRACTS)),
        'nominal_tick_m': s.positive_exact,
        'nominal_user_unit_m': s.positive_exact,
        'canonical_tick_nm': positive_nm,
        'gds_units_first_nominal': s.positive_exact,
        'encoding': s.literal('GDS base16 REAL8 round-nearest ties-to-even 56-bit mantissa'),
        'equivalence': s.text,
        'geometry_quantization': s.literal('forbidden'),
        'source_tick_policy': s.literal('preserve integers without snap'),
        'output_xy_range': s.literal((-2147483648, 2147483647)),
        'output_nominal_selection': s.text,
        'nominal_source': s.obj({
            'identity': s.text,
            'kind': s.enum('hand_authored_test_choice', 'pdk_declared', 'tool_captured_declared'),
            'basis': s.text,
        }),
    })

    cdl_v1 = s.obj({
        'id': s.literal('layauto_cdl_dialect/1'),
        'case_sensitivity': s.literal('sensitive'),
        'directive_case': s.enum('sensitive', 'insensitive'),
        'identifier_charset': s.enum('legacy_alnum', 'standard_spice'),
        'device_prefixes': s.array(s.text, nonempty=True),
        'continuation': s.enum('unsupported', 'leading_plus'),
        'comments': s.obj({
            'full_line_star': s.boolean,
            'inline_dollar': s.boolean,
            'pininfo_comment': s.boolean,
        }),
        'supported_directives': s.literal(('.SUBCKT', '.ENDS')),
        'optional_readonly_directives': s.array(s.enum('.GLOBAL')),
        'numeric_suffixes': s.dictionary(s.positive_exact),
        'allow_decimal_literals': s.boolean,
        'allow_scientific_notation': s.boolean,
        'parameter_key_case': s.enum('sensitive', 'insensitive'),
        'ends_name_policy': s.enum('exact_matching', 'optional_or_matching'),
        'dependency_closure': s.literal('empty_only'),
        'semantic_comparator': s.enum('layauto_cdl_semantic/1'),
        'models_ref': s.literal('physical.json#/models'),
    })

    formats_v1 = s.obj({
        'schema_version': owner_ver,
        'geometry_capability': gds_cap_v1,
        'unit_scale_contract': unit_v1,
        'cdl_dialect': cdl_v1,
        'limits': s.obj({
            'max_records': s.positive,
            'max_bytes_per_text_file': s.positive,
            'max_json_depth': s.positive,
            'safe_json_yaml_subset_only': s.literal(True),
            'duplicate_unknown_keys': s.literal('reject'),
            'floats_nan_inf_executable_tags': s.literal('reject'),
        }),
    })

    def coord_v1(value: Value, path: str) -> None:
        if not isinstance(value, FrozenMap):
            raise s.SchemaError(path, 'expected coordinate projection object')
        if 'id' not in value:
            raise s.SchemaError(path + '/id', 'required field missing', 'MissingField')
        version = value['id']
        if version == s.LAYER_DISCRETIZATION:
            s.obj({
                'id': s.literal(s.LAYER_DISCRETIZATION),
                'classification': s.enum('synthetic', 'tool_captured'),
                'units_ref': s.text,
                'frame_origin_nm': s.array(s.integer, length=2),
                'layers': s._layer_map,
            })(value, path)
        else:
            raise s.SchemaError(path + '/id', 'unsupported coordinate projection version', 'UnsupportedSchema')

    coordinate_v1 = s.obj({'schema_version': owner_ver, 'coordinate_projection': coord_v1})

    rule_params_v1 = s.obj({}, {
        'margin_nm': nonnegative_nm,
        'active_enclosure_nm': nonnegative_nm,
        'enclosure_nm': nonnegative_nm,
        'min_distance_nm': nonnegative_nm,
        'terminal_order': terminal_order_check,
        'ordered_eco_commit_count': s.natural,
        'unknown_nonconductor_policy': s.text,
        'disconnected_label_policy': s.text,
    })

    rules_v1 = s.obj({
        'schema_version': owner_ver,
        'rules': s.array(s.obj({
            'id': s.text,
            'scope': s.text,
            'predicate': s.text,
            'relation_basis': s.enum('geometry_only', 'same_component', 'none'),
            'schema_version': s.literal('layauto-rule/1'),
            'unit': s.literal('nm'),
            'parameters': rule_params_v1,
            'source': s.obj({
                'classification': s.enum('hand_authored_synthetic', 'pdk_declared', 'tool_captured_declared'),
                'version': s.text,
            }),
            'exact_evaluator_ref': s.text,
            'required_relation_assurance': s.enum('none', 'exact_local_components_plus_bound_context_association'),
            'missing_context_policy': s.literal('reject_indeterminate'),
            'required': s.literal(True),
        }, {
            'profile_ref': s.literal('physical.json#/fin_count_profile'),
            'target_layer': s.text,
        }), nonempty=True),
        'mandatory_rule_policy': s.obj({
            'all_listed_rules_required': s.literal(True),
            'run_before_no_change_closure': s.literal(True),
            'missing_operator_or_context': s.literal('indeterminate_then_reject'),
            'predicate_execution_error': s.literal('error_then_reject'),
            'scope': s.literal('whole_cell'),
            'site_may_disable': s.literal(False),
        }),
    })

    export_policy_v1 = s.obj({
        'schema_version': s.literal('layauto-export-policy/1'),
        'profile_id': s.text,
        'classification': s.enum('synthetic', 'tool_captured', 'expected_policy_sample'),
        'required_artifacts': s.array(s.ARTIFACT, nonempty=True),
        'optional_artifacts': s.array(s.ARTIFACT),
        'output_directory': s.text,
        'object_path_template': s.text,
        'manifest_path_template': s.text,
        'path_token_policy': s.text,
        'relative_path_base': s.literal('site_config.yaml parent'),
        'overwrite': s.literal('reject_existing_final_objects'),
        'publish': s.text,
        'gds_tick_nm': positive_nm,
        'rounding': s.literal('forbidden'),
        'representability': s.text,
        'unit_equivalence_contract': s.enum(*sorted(SUPPORTED_UNIT_CONTRACTS)),
        'cdl_dialect': s.enum(*sorted(SUPPORTED_CDL_DIALECTS)),
        'hash': s.text,
    })

    validation_policy_v1 = s.obj({
        'schema_version': s.literal('layauto-validation-policy/1'),
        'classification': s.enum('synthetic_self_consistency', 'synthetic_fixture_regression', 'tool_captured_self_consistency'),
        'fixture_oracle_required': s.boolean,
        'required': s.STRINGS,
        'normal_terminal_disposition': s.literal('requires_review'),
        'required_violation_disposition': s.literal('reject'),
        'required_execution_error_disposition': s.literal('reject'),
        'checks': s.STRINGS,
        'deferred': s.STRINGS,
        'deferred_coverage': s.literal('none'),
        'deferred_is_pass': s.literal(False),
        'production_acceptance': s.literal(False),
        'check_obligations': s.array(s.obj({
            'check_id': s.text,
            'inputs': s.STRINGS,
            'expected_proof': s.text,
            'status': s.enum('required_local', 'expected_pass_not_product_run', 'deferred'),
            'original_obligation': s.text,
        })),
    })

    limitations_v1 = s.obj({
        'schema_version': s.literal('layauto-limitations/1'),
        'classification': s.enum('synthetic', 'tool_captured'),
        'tool_captured': s.boolean,
        'real_tool_executed': s.boolean,
        'production_checks': s.obj({key: s.text for key in (
            'model', 'unit_binding', 'query_dialect', 'tool_version', 'pdk', 'body', 'abutment',
            'real_lvs_match', 'real_drc', 'downstream_open_syntax', 'virtuoso_dry_run', 'legacy_virtuoso_readback_scope')}),
        'query_assurance': s.enum('synthetic', 'lvs_matched', 'bound_unverified'),
        'parser_status': s.text,
        'normal_terminal': s.literal('requires_review'),
        'local_only': s.literal(True),
        'unknown_permissions': s.STRINGS,
        'intentional_geometry_cases': s.STRINGS,
        'unsupported': s.STRINGS,
        'truth_inputs': s.STRINGS,
        'oracle_not_input': s.STRINGS,
        'generation': s.text,
        'no_product_acceptance_claim': s.literal(True),
    })

    header_v1 = s.obj({
        'schema_version': s.literal('layauto-query-header/1'),
        'header_id': s.text,
        'query_run_id': s.text,
        'query_database_id': s.maybe(s.text),
        'query_database_absence_reason': s.maybe(s.text),
        'mode': s.enum('dummy_fixture', 'calibre'),
        'classification': s.enum('synthetic', 'tool_captured'),
        'assurance': s.enum('synthetic', 'lvs_matched', 'bound_unverified'),
        'lvs_completion_status': s.enum('not_run', 'unknown', 'completed', 'failed', 'error', 'incomplete'),
        'lvs_match_status': s.enum('not_run', 'unknown', 'matched', 'mismatched', 'unmatched'),
        'top_identities': s.obj({'layout': s.text, 'source': s.text}),
        'hierarchy_mode': s.literal('flat'),
        'layout': s.FILE_REF,
        'source_netlist': s.obj({
            'uri': s.text,
            'sha256': s.sha256,
            'include_library_preprocess_closure': s.array(s.FILE_REF),
            'empty_closure_sha256': s.sha256,
            'preprocess': s.literal('none'),
        }),
        'target': s.FILE_REF,
        'closure': s.obj({
            'entries': s.array(s.FILE_REF),
            'canonical_encoding': s.literal('UTF-8 sorted-key compact JSON, array sorted by uri, no LF'),
            'sha256': s.sha256,
        }),
        'tool': s.obj({'name': s.maybe(s.text), 'version': s.maybe(s.text), 'executed': s.boolean}),
        'query_dialect_version': s.text,
        'parser_contract_version': s.text,
        'product_parser_version': s.maybe(s.text),
        'query_unit': s.obj({
            'name': s.text,
            'metres_per_unit': s.positive_exact,
            'geometry_precision': s.positive,
            'axis_order': s.array(s.enum('x', 'y'), length=2),
        }),
        'geometry_unit_contract': s.text,
        'raw': s.array(s.obj({
            'capability': s.enum('instance_xref', 'net_xref', 'device_regions', 'net_regions'),
            'uri': s.text,
            'sha256': s.sha256,
        }), nonempty=True),
        'limitations_ref': s.text,
    })

    context_shape_v1 = s.obj({'id': s.text, 'layer': s.text, 'bbox': exact_bbox})
    body_v1 = s.obj({
        'schema_version': s.literal('layauto-body-context/1'),
        'classification': s.enum('synthetic', 'tool_captured'),
        'author': s.text,
        'source': s.text,
        'read_only': s.literal(True),
        'exported': s.literal(False),
        'top': s.text,
        'frame_id': s.text,
        'frame_bbox_nm': exact_bbox,
        'coordinate_frame': s.literal('source local frame; identity transform'),
        'unit': s.obj({'name': s.text, 'metres_per_tick': s.positive_exact}),
        'profile_ref': s.text,
        'operator_ref': s.text,
        'production_matched_body_evidence': s.boolean,
        'lvs_status': s.enum('not_run', 'unknown', 'matched'),
        'local_bindings': s.array(context_shape_v1),
        'shapes': s.array(context_shape_v1),
        'associations': s.array(s.obj({key: s.text for key in (
            'device', 'local_body', 'external_body', 'tap', 'external_rail', 'local_rail', 'expected_semantic_rail')})),
        'source_gds': s.FILE_REF,
    })

    requests_v1 = s.obj({
        'schema_version': s.literal('layauto-query-requests/1'),
        'source': s.text,
        'requests': s.array(s.obj({
            'capability': s.enum('device_regions', 'net_regions'),
            'path': s.text,
            'object': s.text,
            'command_intent': s.text,
            'record_ids': s.array(s.text, nonempty=True),
        })),
    })

    dialect_v1 = s.obj({
        'schema_version': s.literal('layauto-calibre-query-dialect/1'),
        'id': s.text,
        'classification': s.enum('synthetic', 'tool_captured'),
        'tool_version': s.maybe(s.text),
        'production_verified': s.boolean,
        'encoding': s.obj({
            'charset': s.enum('ascii', 'utf-8'),
            'line_endings': s.enum('lf', 'crlf_or_lf'),
            'allow_blank_lines': s.boolean,
            'allow_leading_trailing_whitespace': s.boolean,
        }),
        'xref': s.obj({
            'format_version': s.positive,
            'header_prefix': s.text,
            'layout_system': s.text,
            'source_system': s.text,
            'generator_line_prefix': s.text,
            'end_of_header': s.text,
            'net_summary_prefix': s.text,
            'identifier_charset': s.enum('legacy_alnum', 'standard_spice'),
        }),
        'net_names': s.obj({
            'command_token': s.text,
            'opener_precision_mode': s.enum('fixed_20000', 'match_geometry_precision'),
            'section_header': s.text,
            'terminator': s.text,
        }),
        'response': s.obj({
            'device_command_token': s.text,
            'net_command_token': s.text,
            'request_device_intent': s.text,
            'request_net_intent': s.text,
            'info_header': s.text,
            'device_metadata_lines': s.positive,
            'net_metadata_lines': s.positive,
            'section_tuple': s.array(s.text, length=3),
            'geometry_token': s.literal('p'),
            'vertex_count': s.literal(4),
            'terminator': s.text,
        }),
        'geometry': s.obj({
            'raw_axis_order': s.array(s.enum('x', 'y'), length=2),
            'precision': s.positive,
            'raw_unit': s.text,
            'metres_per_unit': s.positive_exact,
            'raw_tick_nm': s.positive_exact,
            'rectangle_proof': s.text,
            'quality': s.enum('exact'),
        }),
    }, {
        'source_version': s.text,
        'source_refs': s.array(s.obj({'repository_path': s.text, 'sha256': s.sha256})),
    })

    return {
        'site': site_v1,
        'tech': tech_v1,
        'drawn': drawn_v1,
        'derived': derived_v1,
        'physical': physical_v1,
        'formats': formats_v1,
        'coordinate': coordinate_v1,
        'rules': rules_v1,
        'export_policy': export_policy_v1,
        'validation_policy': validation_policy_v1,
        'limitations': limitations_v1,
        'header': header_v1,
        'body': body_v1,
        'requests': requests_v1,
        'dialect': dialect_v1,
    }


def validate_generic_payload(doc: FrozenMap, kind: str) -> None:
    from . import schema as s

    if kind == 'formats':
        limits = s._map(doc['limits'])
        for field, ceiling in (('max_records', GLOBAL_MAX_RECORDS),
                               ('max_bytes_per_text_file', GLOBAL_MAX_TEXT_BYTES),
                               ('max_json_depth', GLOBAL_MAX_JSON_DEPTH)):
            if s._int(limits[field]) > ceiling:
                raise s.SchemaError(f'/limits/{field}', 'profile may tighten but not widen schema ceiling', 'InvalidLimit')
        cap = s._map(doc['geometry_capability'])
        allowed_vers = tuple(s._int(v) for v in s._array(cap['allowed_versions']))
        s._unique(s._array(cap['allowed_versions']), '/geometry_capability/allowed_versions')
        out_ver = cap['output_version']
        if out_ver != 'preserve_source' and s._int(out_ver) not in allowed_vers:
            raise s.SchemaError('/geometry_capability/output_version', 'output_version must be in allowed_versions', 'InvalidSchema')
        s._unique(s._array(cap['supported_elements']), '/geometry_capability/supported_elements')
        if 'BOUNDARY' not in s._array(cap['supported_elements']):
            raise s.SchemaError('/geometry_capability/supported_elements', 'BOUNDARY must be supported')
        if cap['text_policy'] == 'passthrough_readonly' and 'TEXT' not in s._array(cap['supported_elements']):
            raise s.SchemaError('/geometry_capability/text_policy', 'TEXT passthrough requires TEXT in supported_elements')
        if cap['unknown_stream_key_policy'] == 'passthrough_readonly':
            keys = s._array(cap.get('passthrough_stream_keys', ()))
            if not keys:
                raise s.SchemaError('/geometry_capability/passthrough_stream_keys', 'passthrough_stream_keys required when unknown_stream_key_policy is passthrough_readonly')
        unit = s._map(doc['unit_scale_contract'])
        tick_m = rational(unit['nominal_tick_m'])
        user_m = rational(unit['nominal_user_unit_m'])
        if unit['id'] == 'toy_gds_real8_nm/1':
            if tick_m != Fraction(1, 1_000_000_000) or user_m != Fraction(1, 1_000_000):
                raise s.SchemaError('/unit_scale_contract/nominal_tick_m', 'toy_gds_real8_nm/1 fixes source nominal tick at 1 nm and user unit at 1 micrometre', 'UnitDeclarationConflict')
        if rational(unit['gds_units_first_nominal']) != tick_m / user_m:
            raise s.SchemaError('/unit_scale_contract/gds_units_first_nominal', 'tick/user unit declarations disagree', 'UnitDeclarationConflict')
        raw_can = unit['canonical_tick_nm']
        can_nm = Fraction(raw_can) if type(raw_can) is int else rational(raw_can)
        ratio = (tick_m * 1_000_000_000) / can_nm
        if ratio.denominator != 1 or ratio <= 0:
            raise s.SchemaError('/unit_scale_contract/canonical_tick_nm', 'source tick must be a positive integer multiple of canonical_tick_nm', 'UnitDeclarationConflict')
        cdl = s._map(doc['cdl_dialect'])
        prefixes = s._array(cdl['device_prefixes'])
        s._unique(prefixes, '/cdl_dialect/device_prefixes')
        for idx, p in enumerate(prefixes):
            if len(s._str(p)) != 1 or not s._str(p).isalpha():
                raise s.SchemaError(f'/cdl_dialect/device_prefixes/{idx}', 'device prefix must be a single letter')
        if not s._map(cdl['numeric_suffixes']):
            raise s.SchemaError('/cdl_dialect/numeric_suffixes', 'at least one numeric suffix is required')
    elif kind == 'physical':
        models = s._map(doc['models'])
        if not models:
            raise s.SchemaError('/models', 'at least one model is required')
        for name, model_value in models.items():
            model = s._map(model_value)
            axes = s._map(model['parameter_axes'])
            req = s._array(model['required_parameters'])
            opt = s._array(model.get('optional_parameters', ()))
            defaults = s._map(model['default_parameters'])
            s._unique(req, f'/models/{name}/required_parameters')
            s._unique(opt, f'/models/{name}/optional_parameters')
            if set(req) & set(opt):
                raise s.SchemaError(f'/models/{name}/optional_parameters', 'required and optional parameters overlap', 'ModelDeclarationConflict')
            if set(req) | set(opt) != set(axes):
                raise s.SchemaError(f'/models/{name}/required_parameters', 'required+optional parameters must match declared axes', 'ModelDeclarationConflict')
            if not set(defaults) <= set(opt):
                raise s.SchemaError(f'/models/{name}/default_parameters', 'default_parameters must be a subset of optional_parameters', 'ModelDeclarationConflict')
            if not _CORE_REQUIRED_AXES <= set(axes.values()):
                raise s.SchemaError(f'/models/{name}/parameter_axes', 'model must declare core five FinFET axes', 'ModelDeclarationConflict')
            if len(set(axes.values())) != len(axes):
                raise s.SchemaError(f'/models/{name}/parameter_axes', 'duplicate semantic axis in model', 'ModelDeclarationConflict')
            guaranteed = set(req) | set(defaults)
            for param_name, axis_name in axes.items():
                if axis_name in _CORE_REQUIRED_AXES and param_name not in guaranteed:
                    raise s.SchemaError(
                        f'/models/{name}/optional_parameters',
                        f'core axis {axis_name!r} parameter {param_name!r} must be in required_parameters or default_parameters',
                        'ModelDeclarationConflict',
                    )
        fin = s._map(doc['fin_count_profile'])
        w = Fraction(fin['fin_width_nm']) if type(fin['fin_width_nm']) is int else rational(fin['fin_width_nm'])
        p = Fraction(fin['fin_pitch_nm']) if type(fin['fin_pitch_nm']) is int else rational(fin['fin_pitch_nm'])
        if w >= p:
            raise s.SchemaError('/fin_count_profile', 'fin width must be less than pitch', 'ProfileDeclarationConflict')
        s._unique(s._array(doc['required_operator_refs']), '/required_operator_refs')
    elif kind == 'rules':
        s._index(doc['rules'], 'id', '/rules')
        _validate_generic_rules(doc)
    elif kind == 'validation_policy':
        required_checks, deferred_checks = s._array(doc['required']), s._array(doc['deferred'])
        s._unique(required_checks + deferred_checks, '/required')
        s._unique(s._array(doc['checks']), '/checks')
        s._index(doc['check_obligations'], 'check_id', '/check_obligations')
        oracle_req = bool(doc['fixture_oracle_required'])
        expected_req = set(CORE_LOCAL_CHECKS) | {'all_mandatory_rules'} | set(_REPORTS)
        if oracle_req:
            expected_req.add('fixture_oracle')
        if set(required_checks) != expected_req:
            raise s.SchemaError('/required', 'required checks disagree with layauto-validation-policy/1 obligations')
        if set(deferred_checks) != set(EXTERNAL_CHECKS):
            raise s.SchemaError('/deferred', 'deferred checks must match external obligations')
    elif kind == 'dialect':
        geom = s._map(doc['geometry'])
        axis_order = s._array(geom['raw_axis_order'])
        if set(axis_order) != {'x', 'y'}:
            raise s.SchemaError('/geometry/raw_axis_order', 'axis_order must be a permutation of x and y')
        expected_tick = rational(geom['metres_per_unit']) * 1_000_000_000 / s._int(geom['precision'])
        if rational(geom['raw_tick_nm']) != expected_tick:
            raise s.SchemaError('/geometry/raw_tick_nm', 'precision and tick unit disagree', 'UnitDeclarationConflict')


def _validate_generic_rules(doc: FrozenMap) -> None:
    from . import schema as s

    variants: dict[str, tuple[set[str], str, str, bool, bool]] = {
        'layauto-predicate/frame_containment/1': ({'margin_nm'}, 'geometry_only', 'none', False, False),
        'layauto-predicate/fin_grid/1': (set(), 'geometry_only', 'none', True, False),
        'layauto-predicate/device_recognition/1': (set(), 'geometry_only', 'none', True, False),
        'layauto-predicate/body_context/1': ({'active_enclosure_nm'}, 'same_component', 'exact_local_components_plus_bound_context_association', False, False),
        'layauto-predicate/connector_enclosure/1': ({'enclosure_nm'}, 'geometry_only', 'none', False, False),
        'layauto-predicate/effective_spacing/1': ({'min_distance_nm'}, 'geometry_only', 'none', False, True),
        'layauto-predicate/raw_spacing/1': ({'min_distance_nm'}, 'geometry_only', 'none', False, True),
        'layauto-predicate/terminal_graph/1': ({'terminal_order'}, 'same_component', 'exact_local_components_plus_bound_context_association', False, False),
        'layauto-predicate/no_change_lifecycle/1': ({'ordered_eco_commit_count'}, 'geometry_only', 'none', False, False),
        'layauto-predicate/annotation_coverage/1': ({'unknown_nonconductor_policy', 'disconnected_label_policy'}, 'none', 'none', False, False),
    }
    seen_non_spacing: set[str] = set()
    spacing_count = 0
    for index, item in enumerate(s._array(doc['rules'])):
        row = s._map(item)
        evaluator = s._str(row['exact_evaluator_ref'])
        if evaluator not in variants:
            raise s.SchemaError(f'/rules/{index}/exact_evaluator_ref', 'unsupported rule variant', 'UnsupportedRuleVariant')
        keys, relation, assurance, needs_profile, needs_target = variants[evaluator]
        if (set(s._map(row['parameters'])) != keys
                or row['relation_basis'] != relation
                or row['required_relation_assurance'] != assurance):
            raise s.SchemaError(f'/rules/{index}', 'rule parameters/relation/assurance conflict with evaluator variant', 'RuleDeclarationConflict')
        if ('profile_ref' in row) != needs_profile:
            raise s.SchemaError(f'/rules/{index}/profile_ref', 'rule profile reference missing or inappropriate', 'RuleDeclarationConflict')
        if ('target_layer' in row) != needs_target:
            raise s.SchemaError(f'/rules/{index}/target_layer', 'rule target_layer missing or inappropriate', 'RuleDeclarationConflict')
        if needs_target:
            spacing_count += 1
        else:
            if evaluator in seen_non_spacing:
                raise s.SchemaError(f'/rules/{index}/exact_evaluator_ref', 'duplicate core non-spacing evaluator', 'RuleDeclarationConflict')
            seen_non_spacing.add(evaluator)
    required_non_spacing = {k for k, v in variants.items() if not v[4]}
    missing_core = sorted(required_non_spacing - seen_non_spacing)
    if missing_core:
        raise s.SchemaError('/rules', 'missing required core evaluators: ' + ', '.join(missing_core), 'RuleDeclarationConflict')
    if spacing_count == 0:
        raise s.SchemaError('/rules', 'at least one spacing rule is required', 'RuleDeclarationConflict')


def validate_generic_tech_cross_fields(tech: FrozenMap) -> None:
    """Cross-owner validation for layauto-tech-owner/1 bundles."""
    from layauto_v2.domain.profile_dialects import (
        CDL_TOKEN_AXES,
        CdlLiteralError,
        parse_cdl_literal,
        resolve_cdl_dialect,
    )
    from . import schema as s

    drawn = s._map(tech['drawn'])
    derived = s._map(tech['derived'])
    physical = s._map(tech['physical'])
    formats = s._map(tech['formats'])
    rules_doc = s._map(tech['rules'])
    rules = s._index(rules_doc['rules'], 'id', '/rules/rules')
    layers = s._index(drawn['layers'], 'name', '/drawn/layers')
    registry = s._index(derived['derived_registry'], 'id', '/derived/derived_registry')
    operators = s._map(physical['operators'])
    required = s._array(physical['required_operator_refs'])
    body_profile = s._map(physical['body_context_profile'])
    body_operator = s._str(body_profile['operator_ref'])
    extraction_body = s._map(physical['device_extraction_contract'])['body_operator_ref']
    if body_operator != 'body_context/2' or extraction_body != body_operator or body_operator not in required or body_operator not in operators:
        raise s.SchemaError('/physical/body_context_profile/operator_ref', 'required body operator is unavailable or inconsistent', 'RequiredBodyOperatorUnavailable')
    if set(required) != _SUPPORTED_OPERATORS or set(operators) != _SUPPORTED_OPERATORS:
        raise s.SchemaError('/physical/required_operator_refs', 'required operators must resolve to the supported operator set', 'RequiredOperatorUnavailable')

    conductor_roles = {'diffusion', 'gate', 'interconnect', 'body'}
    cut_targets: set[str] = set()
    stream_keys: set[tuple[Value, Value, Value]] = set()
    for name, layer in layers.items():
        stream = s._map(layer['stream_key'])
        key = (stream['element'], stream['layer'], stream['datatype'])
        if key in stream_keys:
            raise s.SchemaError(f'/drawn/layers/{name}/stream_key', 'duplicate stream key', 'LayerMapConflict')
        stream_keys.add(key)
        if s._int(stream['layer']) > 32767 or s._int(stream['datatype']) > 32767:
            raise s.SchemaError(f'/drawn/layers/{name}/stream_key', 'stream key exceeds signed GDS INT2 range')
        references = s._array(layer['derived_layer_refs'])
        s._unique(references, f'/drawn/layers/{name}/derived_layer_refs')
        for ref in references:
            target = registry.get(s._str(ref))
            if target is None or target['target_layer'] != name:
                raise s.SchemaError(f'/drawn/layers/{name}/derived_layer_refs', 'derived reference missing or points to another layer', 'LayerMapConflict')
        role = layer['role']
        connector_fields = {'electrical_connects', 'contact_predicate', 'enclosure_rule'}
        cut_fields = {'cut_target', 'effective_geometry_operator'}
        if role in ('contact', 'via', 'body_contact'):
            if not connector_fields <= set(layer):
                raise s.SchemaError(f'/drawn/layers/{name}', 'connector declaration is incomplete')
            pair = s._array(layer['electrical_connects'])
            s._unique(pair, f'/drawn/layers/{name}/electrical_connects')
            if any(s._str(ref) not in layers for ref in pair):
                raise s.SchemaError(f'/drawn/layers/{name}/electrical_connects', 'unknown conductor layer', 'LayerMapConflict')
            if role == 'body_contact':
                if layers[s._str(pair[0])]['role'] != 'body' or layers[s._str(pair[1])]['role'] != 'interconnect':
                    raise s.SchemaError(f'/drawn/layers/{name}/electrical_connects', 'body_contact must connect (body, interconnect)', 'LayerMapConflict')
            elif any(layers[s._str(ref)]['role'] not in conductor_roles for ref in pair):
                raise s.SchemaError(f'/drawn/layers/{name}/electrical_connects', 'connector endpoints must be conductor layers', 'LayerMapConflict')
            if s._str(layer['enclosure_rule']) not in rules:
                raise s.SchemaError(f'/drawn/layers/{name}/enclosure_rule', 'unknown rule', 'RuleDeclarationConflict')
        elif connector_fields & set(layer):
            raise s.SchemaError(f'/drawn/layers/{name}', 'connector fields on nonconnector layer')
        if role == 'cut':
            if (not cut_fields <= set(layer)
                    or s._str(layer['cut_target']) not in layers
                    or layers[s._str(layer['cut_target'])]['role'] not in ('interconnect', 'gate')
                    or layer['effective_geometry_operator'] not in operators):
                raise s.SchemaError(f'/drawn/layers/{name}', 'cut target/operator reference invalid (cut_target must be interconnect or gate)', 'LayerMapConflict')
            cut_targets.add(s._str(layer['cut_target']))
        elif cut_fields & set(layer):
            raise s.SchemaError(f'/drawn/layers/{name}', 'cut fields on noncut layer')

    for name, item in registry.items():
        target = layers.get(s._str(item['target_layer']))
        if target is None or name not in s._array(target['derived_layer_refs']):
            raise s.SchemaError(f'/derived/derived_registry/{name}/target_layer', 'derived/drawn references must agree in both directions', 'LayerMapConflict')
        s._unique(s._array(item['carries']), f'/derived/derived_registry/{name}/carries')

    for index, rule_item in enumerate(s._array(rules_doc['rules'])):
        row = s._map(rule_item)
        ev = s._str(row['exact_evaluator_ref'])
        if ev == 'layauto-predicate/effective_spacing/1':
            target_name = s._str(row['target_layer'])
            if target_name not in cut_targets:
                raise s.SchemaError(f'/rules/rules/{index}/target_layer', 'effective_spacing target_layer must be targeted by a cut layer', 'RuleDeclarationConflict')
        elif ev == 'layauto-predicate/raw_spacing/1':
            target_name = s._str(row['target_layer'])
            if target_name not in layers or layers[target_name]['role'] not in conductor_roles:
                raise s.SchemaError(f'/rules/rules/{index}/target_layer', 'raw_spacing target_layer must be a declared conductor layer', 'RuleDeclarationConflict')

    cdl_dialect = resolve_cdl_dialect(formats)
    models = s._map(physical['models'])
    for model_name, model_value in models.items():
        model_doc = s._map(model_value)
        axes = s._map(model_doc['parameter_axes'])
        if cdl_dialect.parameter_key_case == 'insensitive':
            seen_lower: dict[str, str] = {}
            for param_key in sorted(axes):
                low = param_key.lower()
                if low in seen_lower:
                    raise s.SchemaError(
                        f'/physical/models/{model_name}/parameter_axes/{param_key}',
                        f'case-colliding parameter names {seen_lower[low]!r} and {param_key!r} under case-insensitive CDL dialect',
                        'ModelDeclarationConflict',
                    )
                seen_lower[low] = param_key
        defaults = s._map(model_doc['default_parameters'])
        allowed_tokens_map = s._map(model_doc['allowed_tokens']) if 'allowed_tokens' in model_doc else None
        if allowed_tokens_map is not None:
            for tok_key in allowed_tokens_map:
                if tok_key not in axes or s._str(axes[tok_key]) not in CDL_TOKEN_AXES:
                    raise s.SchemaError(
                        f'/physical/models/{model_name}/allowed_tokens/{tok_key}',
                        'allowed_tokens key must reference a declared token axis',
                        'ModelDeclarationConflict',
                    )
        for def_key, def_val in defaults.items():
            axis = s._str(axes[def_key])
            allowed_toks: tuple[str, ...] | None = None
            if allowed_tokens_map is not None and def_key in allowed_tokens_map:
                allowed_toks = tuple(s._str(x) for x in s._array(allowed_tokens_map[def_key]))
            try:
                parse_cdl_literal(axis, s._str(def_val), cdl_dialect, allowed_toks)
            except CdlLiteralError as exc:
                raise s.SchemaError(
                    f'/physical/models/{model_name}/default_parameters/{def_key}',
                    f'invalid default parameter literal: {exc}',
                    'ModelDeclarationConflict',
                ) from exc

    body_types = s._map(body_profile['types'])
    if set(body_types) != set(models):
        raise s.SchemaError('/physical/body_context_profile/types', 'body type model references must match model registry', 'ModelDeclarationConflict')
    for model, pair_value in body_types.items():
        body_layer, tap = s._array(pair_value)
        if s._str(body_layer) not in layers or s._str(tap) not in layers:
            raise s.SchemaError(f'/physical/body_context_profile/types/{model}', 'unknown body/tap layer', 'LayerMapConflict')
        if layers[s._str(body_layer)]['role'] != 'body' or layers[s._str(tap)]['role'] != 'body_contact':
            raise s.SchemaError(f'/physical/body_context_profile/types/{model}', 'body/tap declaration has incompatible layer roles', 'LayerMapConflict')
