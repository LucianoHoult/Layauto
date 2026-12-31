"""W035 R4-01 & R4-02 regression tests: cryptographic binding re-anchoring and graph/fragment integrity."""
from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

import pytest

from docs.tasks.W027.example import stage_sample
from layauto_v2 import pipeline
from layauto_v2.derive.body_relations import expected_channel_binding_ref, expected_terminal_binding_ref
from layauto_v2.domain.artifacts import ExportError
from layauto_v2.domain.channel_identity import ChannelSeed, RationalRect
from layauto_v2.domain.codec import FrozenMap, digest
from layauto_v2.domain.evidence import EvidenceRecord
from layauto_v2.domain.geometry import GeometryRecordId
from layauto_v2.domain.identifiers import CellId, NetId
from layauto_v2.domain.local_connectivity import VERSION as LOCAL_VERSION, LocalRef
from layauto_v2.domain.net_annotation import AnnotationFragment, AnnotationRef, AnnotationTargetId, NetEvidence
from layauto_v2.domain.publication import SealedContext, SnapshotDiagnosticError, Stage5Request
from layauto_v2.domain.publication_codec import content_ref, encode_record
from layauto_v2.domain.regions import RegionRef
from layauto_v2.importers.config import load_document
from layauto_v2.normalization.component import normalize
from layauto_v2.normalization.geometry_input import geometry_from_inputs_ready
from layauto_v2.normalization.net_annotation import _capture_binding
from layauto_v2.repository import PublicationRepository
from w023_cases import capture


def _replace_snapshot_in_repo(repo: PublicationRepository, head_ref, new_state: FrozenMap):
    head = repo.read(head_ref)
    old_snap = repo.read(head.snapshot_ref)
    new_snap = replace(old_snap, state=new_state)
    new_snap_ref = content_ref(new_snap)
    old_ev = repo.read(head.event_ref)
    new_ev = replace(old_ev, snapshot_ref=new_snap_ref)
    new_ev_ref = content_ref(new_ev)
    new_head = replace(head, snapshot_ref=new_snap_ref, event_ref=new_ev_ref)
    new_head_ref = content_ref(new_head)
    return new_snap, new_snap_ref, new_ev, new_ev_ref, new_head, new_head_ref


def _assert_tampered_state_rejected(
    repo: PublicationRepository,
    monkeypatch,
    *,
    run_id: str,
    lineage: str,
    base_ctx: SealedContext,
    base_attempt,
    bad_state: FrozenMap,
    tag: str,
) -> None:
    b_snap, b_snap_ref, b_ev, b_ev_ref, b_head, b_head_ref = _replace_snapshot_in_repo(
        repo, base_ctx.head_ref, bad_state
    )
    b_sealed = replace(base_ctx, head_ref=b_head_ref)
    b_sealed_ref = content_ref(b_sealed)
    b_attempt = replace(base_attempt, context_ref=b_sealed_ref)
    b_attempt_ref = content_ref(b_attempt)
    extra = (
        (b_snap_ref, encode_record(b_snap)),
        (b_ev_ref, encode_record(b_ev)),
        (b_head_ref, encode_record(b_head)),
        (b_sealed_ref, encode_record(b_sealed)),
        (b_attempt_ref, encode_record(b_attempt)),
    )
    attempts = dict(repo._root.attempts)
    attempts[run_id] = b_attempt_ref
    heads = dict(repo._root.heads)
    heads[lineage] = b_head_ref

    with monkeypatch.context() as mp:
        mp.setattr(
            repo,
            '_root',
            replace(
                repo._root,
                attempts=tuple(attempts.items()),
                heads=tuple(heads.items()),
                contents=repo._root.contents + extra,
            ),
        )
        with pytest.raises(SnapshotDiagnosticError):
            pipeline.open_constraint_context(repo, run_id, b_sealed_ref)

        close_req = Stage5Request(
            run_id, lineage, b_attempt.revision, b_sealed_ref, b_head_ref, f'r4-close-{tag}'
        )
        closure = pipeline.run_stage5(repo, close_req)
        rec = repo.read(closure.run_record_ref)
        fail = repo.read(rec.failure_ref)
        assert rec.status == 'sealed_no_publication', (tag, rec.status)
        assert fail.category == 'internal' and fail.code == 'InternalStageFailure', (tag, fail)
        with pytest.raises(ExportError) as exp_exc:
            pipeline.export_core_artifacts(repo, run_id, f'r4-no-export-{tag}')
        assert exp_exc.value.code == 'RunNotExportable'


def _rewrite_channels_binding(channels: FrozenMap, new_chan_ref) -> FrozenMap:
    row_binding_val = FrozenMap({
        'type': 'ChannelRef',
        'fields': {'kind': 'binding', 'sha256': new_chan_ref.sha256},
    })
    out = dict(channels)
    out['binding_ref'] = new_chan_ref.to_value()
    for table_key in ('locations', 'associations', 'topology', 'measurements', 'fin_relations', 'comparisons'):
        out[table_key] = tuple(
            FrozenMap({
                **dict(item),
                'fields': FrozenMap({**dict(item['fields']), 'binding_ref': row_binding_val}),
            })
            for item in channels[table_key]
        )
    return FrozenMap(out)


def _recompute_fragment_row(f_row: FrozenMap, new_target_sha: str, new_rects_raw=None) -> tuple[str, FrozenMap]:
    rects_raw = f_row['rectangles'] if new_rects_raw is None else new_rects_raw
    rects = tuple(
        RationalRect(r['x0'], r['y0'], r['x1'], r['y1'])
        for r in rects_raw
    )
    ev_refs = tuple(AnnotationRef('evidence', r['sha256']) for r in f_row['evidence_refs'])
    nets = tuple(NetId(CellId(n['cell']['name']), n['name']) for n in f_row['net_ids'])
    frag = AnnotationFragment(
        AnnotationRef('target', new_target_sha),
        rects,
        ev_refs,
        nets,
        f_row['status'],
        f_row['validity'],
        f_row['schema_version'],
    )
    new_row = FrozenMap({
        **dict(f_row),
        'target_ref': FrozenMap({**dict(f_row['target_ref']), 'sha256': new_target_sha}),
        'rectangles': rects_raw,
    })
    return frag.ref.sha256, new_row


def test_r4_01_and_r4_02_probes_1a_1b_1c_probe_5_and_fragment_tamper_never_close_no_change(tmp_path, monkeypatch):
    """Independently reproduce R4-01 Probes 1A/1B/1C and R4-02 Probe 5 + fragment tampering with full downstream recomputation."""
    repo = PublicationRepository()
    site = stage_sample(tmp_path / 'normal-r4', 'normal')
    ready, s2_req = capture(repo, site, 'r4-normal', lineage='r4-lineage', budget=400)
    sealed_ctx = pipeline.publish_stage2(repo, s2_req)
    assert isinstance(sealed_ctx, SealedContext)
    base_attempt = repo.load_attempt('r4-normal')
    head = repo.read(sealed_ctx.head_ref)
    snap = repo.read(head.snapshot_ref)

    # Confirm clean normal snapshot opens cleanly with our R4-01/R4-02 checks.
    clean_view = pipeline.open_constraint_context(repo, 'r4-normal', base_attempt.context_ref)
    assert clean_view.snapshot == snap

    # Collect authenticated Stage 1 facts so Probe 1B can recompute real downstream channel & terminal binding refs.
    cp = repo.read(ready.checkpoint_ref)
    tool = repo.read(cp.tool_ref)
    parse_audit = repo.read(cp.parse_ref)
    ev_audits = tuple(repo.read(r) for r in cp.evidence_refs)
    geo_in = geometry_from_inputs_ready(ready, cp, parse_audit, tool, ev_audits)
    cb = _capture_binding(geo_in.semantic_input)
    sem = normalize(geo_in.semantic_input)
    assert sem.status != 'error'
    facts = sem.completed
    dev_map = {i.device_id: i for i in facts.device_identities}
    net_map = {i.query_key: i for i in facts.net_identities}
    cseeds = tuple(
        ChannelSeed(s.semantic_id, s.query_key, s.record, dev_map[s.semantic_id].provenance)
        for s in facts.device_seeds
    )
    nevs = tuple(
        NetEvidence(s.semantic_id, s.query_key, s.record, net_map[s.query_key].provenance)
        for s in facts.net_seeds
    )
    derived_uri = cp.ready_value['tech_bundle']['owners']['derived']['path']
    derived_src = next(s for s in tool.sources if s.uri == derived_uri)
    derived_ev = EvidenceRecord('derived', load_document(derived_src), (derived_src.ref(),))
    body_src = next(s for s in tool.sources if s.uri == 'body/context.json')
    gds_src = next(s for s in tool.sources if s.uri == 'source.gds')
    body_ev = EvidenceRecord('body', load_document(body_src), (body_src.ref(), gds_src.ref()))
    unit_ref_val = snap.state['body']['binding']['unit_ref']

    zero_sha = '0' * 64
    orig_conn = snap.state['connectivity']
    orig_regions = snap.state['geometry']['regions']
    orig_ann = snap.state['annotation']
    orig_body = snap.state['body']
    orig_channels = snap.state['channels']
    orig_terms = snap.state['terminals']

    # --- Probe 1A (R4-01): Zero connectivity['binding_id'] and synchronously recompute ALL downstream hashes ---
    zero_op_ref_val = LocalRef('operators', zero_sha).to_value()
    node_remap: dict[str, str] = {}
    new_nodes: dict[str, FrozenMap] = {}
    for old_n, n_row in orig_conn['nodes'].items():
        new_n = digest({
            'schema': LOCAL_VERSION,
            'layer': n_row['layer'],
            'region': orig_regions[n_row['region_id']],
            'binding_ref': zero_op_ref_val,
        })
        node_remap[old_n] = new_n
        new_nodes[new_n] = n_row

    new_edges: dict[str, FrozenMap] = {}
    for _, e_row in orig_conn['edges'].items():
        ep_shas = sorted(node_remap[ep['sha256']] for ep in e_row['endpoints'])
        new_e_row = FrozenMap({
            **dict(e_row),
            'endpoints': tuple(LocalRef('node', s).to_value() for s in ep_shas),
            'binding_ref': zero_op_ref_val,
        })
        new_edges[digest(new_e_row)] = new_e_row

    new_enclosure = tuple(
        FrozenMap({
            **dict(a),
            'node_ref': LocalRef('node', node_remap[a['node_ref']['sha256']]).to_value(),
            'binding_ref': zero_op_ref_val,
        })
        for a in orig_conn['enclosure']
    )

    comp_remap: dict[str, str] = {}
    new_comps: dict[str, tuple[str, ...]] = {}
    for old_c, members in orig_conn['components'].items():
        new_members = tuple(sorted(node_remap[m] for m in members))
        new_c = digest({
            'schema': LOCAL_VERSION,
            'members': tuple(LocalRef('node', m).to_value() for m in new_members),
            'binding_ref': zero_op_ref_val,
        })
        comp_remap[old_c] = new_c
        new_comps[new_c] = new_members

    new_topo = []
    for t_item in orig_channels['topology']:
        f = dict(t_item['fields'])
        f['gate_nodes'] = tuple(LocalRef('node', node_remap[r['sha256']]).to_value() for r in f['gate_nodes'])
        f['gate_components'] = tuple(LocalRef('component', comp_remap[r['sha256']]).to_value() for r in f['gate_components'])
        f['source_node'] = LocalRef('node', node_remap[f['source_node']['sha256']]).to_value()
        f['source_component'] = LocalRef('component', comp_remap[f['source_component']['sha256']]).to_value()
        f['drain_node'] = LocalRef('node', node_remap[f['drain_node']['sha256']]).to_value()
        f['drain_component'] = LocalRef('component', comp_remap[f['drain_component']['sha256']]).to_value()
        new_topo.append(FrozenMap({**dict(t_item), 'fields': FrozenMap(f)}))
    p1a_channels = FrozenMap({**dict(orig_channels), 'topology': tuple(new_topo)})

    p1a_ann_targets = FrozenMap({
        t_sha: FrozenMap({
            **dict(t_row),
            'node': node_remap[t_row['node']],
            'component': comp_remap[t_row['component']],
        })
        for t_sha, t_row in orig_ann['targets'].items()
    })
    p1a_ann_comps = tuple(
        FrozenMap({
            **dict(c_row),
            'component_ref': FrozenMap({**dict(c_row['component_ref']), 'sha256': comp_remap[c_row['component_ref']['sha256']]}),
            'members': tuple(
                FrozenMap({**dict(m), 'sha256': node_remap[m['sha256']]})
                for m in sorted(c_row['members'], key=lambda m: node_remap[m['sha256']])
            ),
        })
        for c_row in orig_ann['components']
    )
    p1a_body_paths = tuple(
        FrozenMap({
            **dict(p),
            'local_body_node_ref': LocalRef('node', node_remap[p['local_body_node_ref']['sha256']]).to_value(),
            'local_body_component_ref': LocalRef('component', comp_remap[p['local_body_component_ref']['sha256']]).to_value(),
            'rail_node_ref': LocalRef('node', node_remap[p['rail_node_ref']['sha256']]).to_value(),
            'rail_component_ref': LocalRef('component', comp_remap[p['rail_component_ref']['sha256']]).to_value(),
        })
        for p in orig_body['paths']
    )
    p1a_terms = []
    for t_row in orig_terms:
        new_nrefs = tuple(
            FrozenMap({**dict(r), 'sha256': node_remap[r['sha256']]})
            for r in sorted(t_row['node_refs'], key=lambda r: node_remap[r['sha256']])
        )
        new_crefs = tuple(
            FrozenMap({**dict(r), 'sha256': comp_remap[r['sha256']]})
            for r in sorted(t_row['component_refs'], key=lambda r: comp_remap[r['sha256']])
        )
        cpath = t_row['context_path']
        if cpath is not None:
            cpath = FrozenMap({
                **dict(cpath),
                'local_body_node_ref': LocalRef('node', node_remap[cpath['local_body_node_ref']['sha256']]).to_value(),
                'local_body_component_ref': LocalRef('component', comp_remap[cpath['local_body_component_ref']['sha256']]).to_value(),
                'rail_node_ref': LocalRef('node', node_remap[cpath['rail_node_ref']['sha256']]).to_value(),
                'rail_component_ref': LocalRef('component', comp_remap[cpath['rail_component_ref']['sha256']]).to_value(),
            })
        p1a_terms.append(FrozenMap({
            **dict(t_row),
            'node_refs': new_nrefs,
            'component_refs': new_crefs,
            'context_path': cpath,
        }))

    probe_1a_state = FrozenMap({
        **dict(snap.state),
        'connectivity': FrozenMap({
            **dict(orig_conn),
            'binding_id': zero_sha,
            'nodes': FrozenMap(new_nodes),
            'edges': FrozenMap(new_edges),
            'enclosure': new_enclosure,
            'components': FrozenMap(new_comps),
        }),
        'channels': p1a_channels,
        'annotation': FrozenMap({
            **dict(orig_ann),
            'targets': p1a_ann_targets,
            'components': p1a_ann_comps,
        }),
        'body': FrozenMap({**dict(orig_body), 'paths': p1a_body_paths}),
        'terminals': tuple(p1a_terms),
    })

    # --- Probe 1B (R4-01): Zero body['binding']['local_ref'] and recompute downstream channel & terminal binding refs ---
    zero_local_ref_val = LocalRef('draft', zero_sha).to_value()
    forged_chan_ref = expected_channel_binding_ref(
        local_ref_value=zero_local_ref_val,
        source_circuit=facts.source,
        channel_seeds=cseeds,
        derived=derived_ev,
        unit_ref_value=unit_ref_val,
    )
    forged_term_ref = expected_terminal_binding_ref(
        local_ref_value=zero_local_ref_val,
        source_circuit=facts.source,
        channel_seeds=cseeds,
        raw_net_evidence=nevs,
        derived=derived_ev,
        body_evidence=body_ev,
        capture_binding=cb,
    )
    probe_1b_state = FrozenMap({
        **dict(snap.state),
        'channels': _rewrite_channels_binding(orig_channels, forged_chan_ref),
        'body': FrozenMap({
            **dict(orig_body),
            'binding': FrozenMap({
                **dict(orig_body['binding']),
                'local_ref': zero_local_ref_val,
                'channel_binding_ref': forged_chan_ref.to_value(),
            }),
        }),
        'terminals': tuple(
            FrozenMap({
                **dict(t_row),
                'target': FrozenMap({
                    **dict(t_row['target']),
                    'binding_ref': FrozenMap({'kind': 'binding', 'sha256': forged_term_ref.sha256}),
                }),
            })
            for t_row in orig_terms
        ),
    })

    # --- Probe 1C (R4-01): Zero annotation['binding_id'] and recompute targets, fragments, components, terminals ---
    zero_ann_ref = AnnotationRef('binding', zero_sha)
    target_remap: dict[str, str] = {}
    p1c_targets: dict[str, FrozenMap] = {}
    for old_t, t_row in orig_ann['targets'].items():
        n_sha = t_row['node']
        n_row = orig_conn['nodes'][n_sha]
        reg_sha = n_row['region_id']
        owner_sha = orig_regions[reg_sha]['owner_id']
        new_tid = AnnotationTargetId(zero_ann_ref, n_row['layer'], GeometryRecordId(owner_sha), RegionRef('region', reg_sha))
        new_t = new_tid.ref.sha256
        target_remap[old_t] = new_t
        p1c_targets[new_t] = FrozenMap({
            **dict(t_row),
            'id': FrozenMap({
                **dict(t_row['id']),
                'binding_ref': FrozenMap({'kind': 'binding', 'sha256': zero_sha}),
            }),
        })
    p1c_frags: dict[str, FrozenMap] = {}
    for _, f_row in orig_ann['fragments'].items():
        new_f_sha, new_f_row = _recompute_fragment_row(f_row, target_remap[f_row['target_ref']['sha256']])
        p1c_frags[new_f_sha] = new_f_row
    p1c_ann_comps = tuple(
        FrozenMap({
            **dict(c_row),
            'target_refs': tuple(
                FrozenMap({**dict(r), 'sha256': target_remap[r['sha256']]})
                for r in sorted(c_row['target_refs'], key=lambda r: target_remap[r['sha256']])
            ),
        })
        for c_row in orig_ann['components']
    )
    p1c_terms = tuple(
        FrozenMap({
            **dict(t_row),
            'annotation_target_refs': tuple(
                FrozenMap({**dict(r), 'sha256': target_remap[r['sha256']]})
                for r in sorted(t_row['annotation_target_refs'], key=lambda r: target_remap[r['sha256']])
            ),
        })
        for t_row in orig_terms
    )
    probe_1c_state = FrozenMap({
        **dict(snap.state),
        'annotation': FrozenMap({
            **dict(orig_ann),
            'binding_id': zero_sha,
            'targets': FrozenMap(p1c_targets),
            'fragments': FrozenMap(p1c_frags),
            'components': p1c_ann_comps,
        }),
        'body': FrozenMap({
            **dict(orig_body),
            'binding': FrozenMap({
                **dict(orig_body['binding']),
                'annotation_binding_ref': zero_ann_ref.to_value(),
            }),
        }),
        'terminals': p1c_terms,
    })

    # --- Probe 5 (R4-02): Merge disconnected BODY_N and BODY_P into one component and recompute digests ---
    body_n_node = next(n for n, r in orig_conn['nodes'].items() if r['layer'] == 'BODY_N')
    body_p_node = next(n for n, r in orig_conn['nodes'].items() if r['layer'] == 'BODY_P')
    body_n_comp = next(c for c, ms in orig_conn['components'].items() if body_n_node in ms)
    body_p_comp = next(c for c, ms in orig_conn['components'].items() if body_p_node in ms)
    assert body_n_comp != body_p_comp
    merged_members = tuple(sorted((body_n_node, body_p_node)))
    op_ref_val = LocalRef('operators', orig_conn['binding_id']).to_value()
    merged_comp_sha = digest({
        'schema': LOCAL_VERSION,
        'members': tuple(LocalRef('node', m).to_value() for m in merged_members),
        'binding_ref': op_ref_val,
    })
    p5_comps = {c: ms for c, ms in orig_conn['components'].items() if c not in (body_n_comp, body_p_comp)}
    p5_comps[merged_comp_sha] = merged_members
    p5_comp_map = {body_n_comp: merged_comp_sha, body_p_comp: merged_comp_sha}
    p5_ann_targets = FrozenMap({
        t_sha: FrozenMap({
            **dict(t_row),
            'component': p5_comp_map.get(t_row['component'], t_row['component']),
        })
        for t_sha, t_row in orig_ann['targets'].items()
    })
    merged_t_shas = sorted(t for t, r in p5_ann_targets.items() if r['component'] == merged_comp_sha)
    p5_ann_comps = [c for c in orig_ann['components'] if c['component_ref']['sha256'] not in (body_n_comp, body_p_comp)]
    template_comp = next(c for c in orig_ann['components'] if c['component_ref']['sha256'] == body_n_comp)
    p5_ann_comps.append(FrozenMap({
        **dict(template_comp),
        'component_ref': FrozenMap({**dict(template_comp['component_ref']), 'sha256': merged_comp_sha}),
        'members': tuple(FrozenMap({'kind': 'node', 'sha256': m}) for m in merged_members),
        'target_refs': tuple(FrozenMap({'kind': 'target', 'sha256': t}) for t in merged_t_shas),
    }))
    p5_body_paths = tuple(
        FrozenMap({
            **dict(p),
            'local_body_component_ref': LocalRef(
                'component', p5_comp_map.get(p['local_body_component_ref']['sha256'], p['local_body_component_ref']['sha256'])
            ).to_value(),
        })
        for p in orig_body['paths']
    )
    p5_terms = []
    for t_row in orig_terms:
        new_crefs = tuple(
            FrozenMap({**dict(r), 'sha256': p5_comp_map.get(r['sha256'], r['sha256'])})
            for r in t_row['component_refs']
        )
        cpath = t_row['context_path']
        if cpath is not None:
            cpath = FrozenMap({
                **dict(cpath),
                'local_body_component_ref': LocalRef(
                    'component',
                    p5_comp_map.get(cpath['local_body_component_ref']['sha256'], cpath['local_body_component_ref']['sha256']),
                ).to_value(),
            })
        p5_terms.append(FrozenMap({**dict(t_row), 'component_refs': new_crefs, 'context_path': cpath}))
    probe_5_state = FrozenMap({
        **dict(snap.state),
        'connectivity': FrozenMap({**dict(orig_conn), 'components': FrozenMap(p5_comps)}),
        'annotation': FrozenMap({
            **dict(orig_ann),
            'targets': p5_ann_targets,
            'components': tuple(p5_ann_comps),
        }),
        'body': FrozenMap({**dict(orig_body), 'paths': p5_body_paths}),
        'terminals': tuple(p5_terms),
    })

    # --- R4-02 Fragment tampering: (a) forged fragment key digest; (b) shrunk fragment rectangle with real recomputed key ---
    first_f_sha, first_f_row = next(iter(orig_ann['fragments'].items()))
    bad_key_frags = dict(orig_ann['fragments'])
    del bad_key_frags[first_f_sha]
    bad_key_frags['f' * 64] = first_f_row
    frag_bad_key_state = FrozenMap({
        **dict(snap.state),
        'annotation': FrozenMap({**dict(orig_ann), 'fragments': FrozenMap(bad_key_frags)}),
    })

    r0 = first_f_row['rectangles'][0]
    shrunk_rect = FrozenMap({**dict(r0), 'x1': r0['x1'] - Fraction(1)})
    shrunk_rects_raw = (shrunk_rect, *first_f_row['rectangles'][1:])
    shrunk_f_sha, shrunk_f_row = _recompute_fragment_row(
        first_f_row, first_f_row['target_ref']['sha256'], new_rects_raw=shrunk_rects_raw
    )
    shrunk_frags = dict(orig_ann['fragments'])
    del shrunk_frags[first_f_sha]
    shrunk_frags[shrunk_f_sha] = shrunk_f_row
    frag_shrunk_cover_state = FrozenMap({
        **dict(snap.state),
        'annotation': FrozenMap({**dict(orig_ann), 'fragments': FrozenMap(shrunk_frags)}),
    })

    for tag, bad_state in (
        ('probe-1a', probe_1a_state),
        ('probe-1b', probe_1b_state),
        ('probe-1c', probe_1c_state),
        ('probe-5', probe_5_state),
        ('frag-bad-key', frag_bad_key_state),
        ('frag-shrunk-cover', frag_shrunk_cover_state),
    ):
        _assert_tampered_state_rejected(
            repo,
            monkeypatch,
            run_id='r4-normal',
            lineage='r4-lineage',
            base_ctx=sealed_ctx,
            base_attempt=base_attempt,
            bad_state=bad_state,
            tag=tag,
        )
