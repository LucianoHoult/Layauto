"""Pure data-driven technology role and rule-family resolvers (no IO or tech/state imports)."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from .codec import FrozenMap, Value, freeze_map, rational
from .geometry import mapping, sequence, text

CONDUCTOR_ROLES = frozenset({'diffusion', 'gate', 'interconnect', 'body'})
LOCAL_CONNECTOR_ROLES = frozenset({'contact', 'via'})

EVALUATOR_FAMILIES: dict[str, str] = {
    'w003-toy-predicate/T01.frame/1': 'frame_containment',
    'layauto-predicate/frame_containment/1': 'frame_containment',
    'w003-toy-predicate/T02.fin_grid/1': 'fin_grid',
    'layauto-predicate/fin_grid/1': 'fin_grid',
    'w003-toy-predicate/T03.recognition/1': 'device_recognition',
    'layauto-predicate/device_recognition/1': 'device_recognition',
    'w004-toy-predicate/T04.body/2': 'body_context',
    'layauto-predicate/body_context/1': 'body_context',
    'w004-toy-predicate/T05.contact_enclosure/2': 'connector_enclosure',
    'layauto-predicate/connector_enclosure/1': 'connector_enclosure',
    'w003-toy-predicate/T06.li_spacing/1': 'effective_spacing',
    'layauto-predicate/effective_spacing/1': 'effective_spacing',
    'w003-toy-predicate/T07.m1_spacing/1': 'raw_spacing',
    'layauto-predicate/raw_spacing/1': 'raw_spacing',
    'w004-toy-predicate/T08.terminal_graph/2': 'terminal_graph',
    'layauto-predicate/terminal_graph/1': 'terminal_graph',
    'w003-toy-predicate/T09.lifecycle/1': 'no_change_lifecycle',
    'layauto-predicate/no_change_lifecycle/1': 'no_change_lifecycle',
    'w003-toy-predicate/T10.coverage/1': 'annotation_coverage',
    'layauto-predicate/annotation_coverage/1': 'annotation_coverage',
}


def rule_evaluator_family(evaluator_ref: object) -> str | None:
    if type(evaluator_ref) is not str:
        return None
    return EVALUATOR_FAMILIES.get(evaluator_ref)


def is_legacy_rule_evaluator(evaluator_ref: object) -> bool:
    return type(evaluator_ref) is str and evaluator_ref.startswith(('w003-toy-predicate/', 'w004-toy-predicate/'))


def exact_nm(value: object) -> int | Fraction:
    """Return exact int when native int, else exact reduced Fraction (never bool/float)."""
    if type(value) is int:
        return value
    if type(value) is Fraction:
        return value
    return rational(value)


def positive_tick(value: object) -> int | Fraction:
    """Return exact positive canonical tick in nm, preserving int for legacy digests."""
    result = exact_nm(value)
    if result <= 0:
        raise ValueError('expected positive exact canonical DBU tick')
    return result


def nonnegative_nm(value: object) -> int | Fraction:
    result = exact_nm(value)
    if result < 0:
        raise ValueError('expected nonnegative exact length in nm')
    return result


@dataclass(frozen=True)
class TechRoleMap:
    frame_layer: str
    diffusion_layers: frozenset[str]
    gate_layers: frozenset[str]
    fin_layers: frozenset[str]
    interconnect_layers: frozenset[str]
    body_layers: frozenset[str]
    conductor_layers: frozenset[str]
    marker_layers: frozenset[str]
    roles_by_layer: FrozenMap
    cut_targets: FrozenMap
    cuts_by_target: FrozenMap
    local_connector_pairs: FrozenMap
    body_connector_pairs: FrozenMap
    connector_enclosure_rules: FrozenMap
    body_types_by_model: FrozenMap

    def cut_layers_for(self, target_layer: str) -> tuple[str, ...]:
        raw = self.cuts_by_target.get(target_layer)
        if raw is None:
            return ()
        return tuple(text(item) for item in sequence(raw))

    def connector_pair(self, connector_layer: str) -> tuple[str, str]:
        raw = self.local_connector_pairs.get(connector_layer)
        if raw is None:
            raw = self.body_connector_pairs.get(connector_layer)
        if raw is None:
            raise KeyError(connector_layer)
        first, second = sequence(raw)
        return text(first), text(second)


def resolve_tech_roles(drawn_payload: FrozenMap,
                       physical_payload: FrozenMap | None = None) -> TechRoleMap:
    """Derive layer roles, cut targets, connector pairs and model body maps from captured owners."""
    rows = tuple(mapping(item) for item in sequence(drawn_payload['layers']))
    roles_by_layer: dict[str, str] = {}
    frames: list[str] = []
    diffusion: set[str] = set()
    gate: set[str] = set()
    fin: set[str] = set()
    interconnect: set[str] = set()
    body: set[str] = set()
    marker: set[str] = set()
    cut_targets: dict[str, str] = {}
    cuts_by_target_lists: dict[str, list[str]] = {}
    local_connectors: dict[str, tuple[str, str]] = {}
    body_connectors: dict[str, tuple[str, str]] = {}
    enclosure_rules: dict[str, str] = {}

    for row in rows:
        name = text(row['name'])
        role = text(row['role'])
        if name in roles_by_layer:
            raise ValueError(f'duplicate layer declaration: {name}')
        roles_by_layer[name] = role
        if role == 'boundary':
            frames.append(name)
        elif role == 'diffusion':
            diffusion.add(name)
        elif role == 'gate':
            gate.add(name)
        elif role == 'fin':
            fin.add(name)
        elif role == 'interconnect':
            interconnect.add(name)
        elif role == 'body':
            body.add(name)
        elif role == 'marker':
            marker.add(name)

    if len(frames) != 1:
        raise ValueError(f'expected exactly one boundary frame layer, found {len(frames)}')
    conductor = frozenset(diffusion | gate | interconnect | body)

    for row in rows:
        name = text(row['name'])
        role = text(row['role'])
        if role == 'cut':
            target = text(row['cut_target'])
            if target not in (interconnect | gate):
                raise ValueError(f'cut layer {name} target {target} must be a declared interconnect or gate layer')
            cut_targets[name] = target
            cuts_by_target_lists.setdefault(target, []).append(name)
        elif role in LOCAL_CONNECTOR_ROLES:
            first_raw, second_raw = sequence(row['electrical_connects'])
            pair = (text(first_raw), text(second_raw))
            if pair[0] not in conductor or pair[1] not in conductor:
                raise ValueError(f'connector {name} must connect two declared conductor layers')
            local_connectors[name] = pair
            enclosure_rules[name] = text(row['enclosure_rule'])
        elif role == 'body_contact':
            first_raw, second_raw = sequence(row['electrical_connects'])
            pair = (text(first_raw), text(second_raw))
            if pair[0] not in body or pair[1] not in interconnect:
                raise ValueError(f'body_contact {name} must connect (body, interconnect) layers')
            body_connectors[name] = pair
            enclosure_rules[name] = text(row['enclosure_rule'])

    body_types: dict[str, tuple[str, str]] = {}
    if physical_payload is not None and 'body_context_profile' in physical_payload:
        profile = mapping(physical_payload['body_context_profile'])
        types_map = mapping(profile['types'])
        for model_name, pair_val in types_map.items():
            b_raw, t_raw = sequence(pair_val)
            b_layer, t_layer = text(b_raw), text(t_raw)
            if b_layer not in body or t_layer not in body_connectors:
                raise ValueError(f'body type mapping for {model_name} references invalid body/tap layer')
            body_types[model_name] = (b_layer, t_layer)

    cuts_by_target: dict[str, Value] = {target: tuple(sorted(names)) for target, names in cuts_by_target_lists.items()}
    return TechRoleMap(
        frame_layer=frames[0],
        diffusion_layers=frozenset(diffusion),
        gate_layers=frozenset(gate),
        fin_layers=frozenset(fin),
        interconnect_layers=frozenset(interconnect),
        body_layers=frozenset(body),
        conductor_layers=conductor,
        marker_layers=frozenset(marker),
        roles_by_layer=freeze_map(roles_by_layer),
        cut_targets=freeze_map(cut_targets),
        cuts_by_target=freeze_map(cuts_by_target),
        local_connector_pairs=freeze_map(local_connectors),
        body_connector_pairs=freeze_map(body_connectors),
        connector_enclosure_rules=freeze_map(enclosure_rules),
        body_types_by_model=freeze_map(body_types),
    )


def find_rule_by_family(rules_payload: FrozenMap, family: str) -> tuple[int, FrozenMap]:
    """Locate the unique rule declaration in a rules payload matching an evaluator family."""
    matches = [
        (index, row)
        for index, item in enumerate(sequence(rules_payload['rules']))
        if rule_evaluator_family((row := mapping(item)).get('exact_evaluator_ref')) == family
    ]
    if len(matches) != 1:
        raise KeyError(f'expected exactly one rule for evaluator family {family}, found {len(matches)}')
    return matches[0]
