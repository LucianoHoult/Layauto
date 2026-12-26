"""W035 R1 contract tests: mixed local + external failures must early-reject before sealing v0."""
from __future__ import annotations

from fractions import Fraction
from shutil import copyfile

import yaml

from docs.tasks.W027.example import stage_sample
from layauto_v2.repository import PublicationRepository
from w005_cases import FIXTURE, rebind, sha, without_cache, write_json
from w013_cases import rewrite_net_response
from w014_cases import change_body
from w018_cases import COORDINATE_URI
from w023_cases import capture
from w034_cases import rejected


def test_partial_m1_query_plus_wrong_external_tap_type_early_rejects_on_local_rail(tmp_path):
    site = stage_sample(tmp_path, 'normal')
    without_cache(site)
    change_body(
        site,
        lambda doc: next(s for s in doc['shapes'] if s['id'] == 'TN.ext').__setitem__('layer', 'BTAP_P'),
    )
    rewrite_net_response(site, 'n_lo', [
        ('toy_li', (28, 30, 34, 55)),
        ('toy_m1', (0, 48, Fraction(901, 20), 58)),
    ])
    repo = PublicationRepository()
    _, request = capture(repo, site, 'r1-partial-type', lineage='r1-partial-type', budget=400)
    failure = rejected(repo, request)
    assert failure.message.startswith('terminal_relations:')
    assert failure.code == 'BodyTargetRailMismatch'
    assert (failure.source.uri, failure.source.field) == ('body/context.json', '/associations/0/local_rail')
    assert failure.source.sha256 == sha(site / 'body/context.json')
    assert not (site / 'outputs').exists()


def test_mn0_wrong_rail_claim_plus_mp0_local_li_selection_early_rejects_on_mp0_type(tmp_path):
    site = stage_sample(tmp_path, 'normal')

    def _edit(doc):
        doc['associations'][0]['expected_semantic_rail'] = 'VDD'
        doc['local_bindings'].append({'id': 'LN', 'layer': 'LI', 'bbox': [28, 30, 34, 55]})
        doc['associations'][1]['local_rail'] = 'LN'

    change_body(site, _edit)
    repo = PublicationRepository()
    _, request = capture(repo, site, 'r1-claim-li', lineage='r1-claim-li', budget=400)
    failure = rejected(repo, request)
    assert failure.message.startswith('terminal_relations:')
    assert failure.code == 'BodyTypeMismatch'
    assert (failure.source.uri, failure.source.field) == ('body/context.json', '/associations/1')
    assert failure.source.sha256 == sha(site / 'body/context.json')
    assert not (site / 'outputs').exists()


def test_wrong_external_rail_plus_missing_btap_n_projection_early_rejects_on_coordinate_owner(tmp_path):
    site = stage_sample(tmp_path, 'normal')
    copyfile(FIXTURE / 'failures/body_wrong_rail/body/context.json', site / 'body/context.json')
    coordinate = site / COORDINATE_URI
    coord_doc = yaml.safe_load(coordinate.read_bytes())
    del coord_doc['coordinate_projection']['layers']['BTAP_N']
    write_json(coordinate, coord_doc)
    rebind(site)

    repo = PublicationRepository()
    _, request = capture(repo, site, 'r1-coord', lineage='r1-coord', budget=400)
    failure = rejected(repo, request)
    assert failure.message.startswith('initialization:')
    assert failure.code == 'RequiredProjectionUnavailable'
    assert (failure.source.uri, failure.source.field) == (COORDINATE_URI, '/coordinate_projection/layers/BTAP_N')
    assert failure.source.sha256 == sha(coordinate)
    assert not (site / 'outputs').exists()
