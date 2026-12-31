"""Render the human view of a frozen Stage 6 report, without reading any records or files."""
from __future__ import annotations

from collections.abc import Iterator
import re

from layauto_v2.domain.codec import FrozenMap, Value
from layauto_v2.domain.geometry import mapping, sequence


def _markdown_bytes(text: str) -> bytes:
    # Escape literal slashes introducing a Unicode escape too. CommonMark
    # collapses doubled backslashes in prose, but leaves \u005c visible.
    text, literals = re.subn(r'(?<!\\)\\+(?=u[0-9a-fA-F]{4}|[\ud800-\udfff])',
                             lambda match: r'\u005c' * len(match[0]), text)
    if literals or re.search(r'[\ud800-\udfff]', text):
        text += '\n' + r'诊断文本中，孤立代理码位显示为 \uXXXX，转义前的原始反斜线显示为 \u005c。' + '\n'
    return text.encode('utf-8', errors='backslashreplace')


def _rows(value: Value) -> Iterator[FrozenMap]:
    return (mapping(row) for row in sequence(value))


def _show(value: Value) -> str:
    if value is None:
        return '—'
    if isinstance(value, tuple):
        return ', '.join(_show(item) for item in value) or '[]'
    if isinstance(value, FrozenMap):
        return ', '.join(f'{key}={_show(item)}' for key, item in value.items()) or '{}'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return str(value).replace('|', r'\|').replace('\r', ' ').replace('\n', ' ')


def _table(first_row: tuple[str, ...], rows: list[tuple[Value, ...]]) -> list[str]:
    def line(cells: tuple[Value, ...]) -> str:
        return '| ' + ' | '.join(_show(cell) for cell in cells) + ' |'

    return [line(first_row), line(('---',) * len(first_row)), *(line(row) for row in rows), '']


def _source(value: Value) -> str:
    source = mapping(value)
    uri = str(source['uri'])
    if source.get('line') is not None:
        uri += f":{_show(source['line'])}"
        if source.get('column') is not None:
            uri += f":{_show(source['column'])}"
    if source.get('field'):
        uri += f"#{_show(source['field'])}"
    return uri


def _comparison(details: FrozenMap) -> list[str]:
    def observation(key: str) -> str:
        value = details[key]
        if value is None:
            return 'null'
        if isinstance(value, FrozenMap) and 'value' in value:
            return f"{_show(value['value'])}（{_show(value)}）"
        return _show(value)

    if 'expected' not in details and 'actual' not in details:
        return []
    parts = [f"字段 {_show(details['field'])}"] if 'field' in details else []
    parts.extend(f'{label} {observation(key)}' for key, label in (('expected', '期望'), ('actual', '实读'))
                 if key in details)
    return ['- ' + '，'.join(parts) + '。']


def _checks(report: FrozenMap, validation: FrozenMap) -> list[str]:
    checks = list(_rows(validation['checks']))
    lines = ['## 验证检查', '', '各行来自同一份 ValidationResult。耗时单位为 ms，空值表示该项没有记录此值。', '']
    lines += _table(('检查', '执行', '覆盖', '严重度', '策略结论', '耗时', '返回码', '原因'), [
        (row['check_id'], row['execution_status'], row['coverage'], row['finding_severity'],
         row['policy_disposition'], row['runtime_ms'], row['return_code'], row['reason'])
        for row in checks])
    for index, row in enumerate(checks):
        if row['execution_status'] not in ('fail', 'error'):
            continue
        lines += [f"**{_show(row['check_id'])}**　{_show(row['reason'])}",
                  '', f"- 定位　{_show(row['localized_refs'])}",
                  f"- 来源　`validation.checks[{index}].details`"]
        details = mapping(row['details'])
        lines.extend(_comparison(details))
        comparisons = details.get('comparisons')
        if isinstance(comparisons, FrozenMap):
            for name, result in comparisons.items():
                comparison = mapping(result)
                if comparison.get('status') in ('fail', 'error'):
                    lines.append(f"- fixture 对照　{name}，详见该检查的 `details.comparisons`。")
                    detail = comparison.get('details')
                    if isinstance(detail, FrozenMap):
                        lines.extend(_comparison(detail))
        integrity = details.get('integrity')
        if isinstance(integrity, FrozenMap):
            lines.append(f"- W029 文件读回　{_show(integrity.get('actual_bytes'))} 字节，"
                         f"SHA-256 `{_show(integrity.get('actual_sha256'))}`，"
                         f"与清单匹配 `{_show(integrity.get('matched'))}`。")
        lines.append('')
    failure = validation['stage_failure']
    if isinstance(failure, FrozenMap):
        lines += [f"原验证 StageFailure 为 `{_show(failure['stage'])}` / `{_show(failure['code'])}`。"
                  f"{_show(failure['reason'])}。详见 `validation.stage_failure`。", '']
    lines += ['### 策略义务与核查依据', '', '冻结策略中列出的各项义务如下。', '']
    lines += _table(('检查', '输入', '应证明的内容', '原义务'), [
        (row['check_id'], row['inputs'], row['expected_proof'], row['original_obligation'])
        for row in _rows(mapping(report['policy'])['check_obligations'])])
    lines += ['各项观测、证据及定位见机读报告的 `validation.checks`。'
              '表中的下标对应同一份 W029 记录。', '']
    for index, row in enumerate(checks):
        refs = sequence(row['evidence_refs'])
        lines.append(f"- `checks[{index}]` {_show(row['check_id'])}　{_show(refs[-1:])}"
                     f"（全部 {len(refs)} 个引用见该行的 `evidence_refs`）")
    return [*lines, '']


def _coverage(report: FrozenMap, run: FrozenMap) -> list[str]:
    coverage = mapping(report['coverage'])
    annotation, body = mapping(coverage['annotation']), mapping(coverage['body'])
    lines = ['## 规则、标注与 body 范围', '',
             f"规则审计 `{_show(run['rule_ref'])}`。", '']
    lines += _table(('规则', '结果', '声明来源'), [
        (r['id'], r['status'], _source(r['source'])) for r in _rows(report['rules'])])
    lines += [f"本地图形 {_show(coverage['local_drawn'])} 个，连接边 {_show(coverage['local_connector_edges'])} 条，"
              f"物理分量 {_show(coverage['local_physical_components'])} 个。"
              f"网络区域 {_show(coverage['net_regions'])} 个，器件区域 {_show(coverage['device_regions'])} 个。", '',
              f"标注范围 `{_show(annotation['scope'])}`，有效性 `{_show(annotation['validity'])}`，"
              f"记录问题 {_show(annotation['issue_count'])} 项。分类数量为 {_show(annotation['classification_counts'])}。"
              f"片段状态为 {_show(annotation['fragment_status_counts'])}，"
              f"片段有效性为 {_show(annotation['fragment_validity_counts'])}。", '']
    lines += _table(('层', '已覆盖面积', '未覆盖面积', '冲突面积', '单位'), [
        (r['layer'], r['covered_area'], r['uncovered_area'], r['conflict_area'], r['unit'])
        for r in _rows(annotation['by_layer'])])
    unannotated = list(_rows(annotation['unannotated']))
    if unannotated:
        lines += ['未标注图形可按以下记录回查。', '']
        lines += _table(('层', '分类', '几何记录'), [
            (r['layer'], r['classification'], r['record_id']) for r in unannotated])
    lines += [f"外部上下文提供 {_show(body['external_shapes'])} 个图形、{_show(body['context_associations'])} 项关联。"
              f"上下文只读 `{_show(body['read_only'])}`，导出外部图形 `{_show(body['exported'])}`，"
              f"并入本地图 `{_show(body['local_graph_union'])}`。"
              f"生产匹配的 body 证据 `{_show(body['production_matched_body_evidence'])}`，"
              f"LVS 状态 `{_show(body['lvs_status'])}`。", '']
    lines += _table(('器件', '本地 body', '外部 body', 'tap', '外部电源轨', '关联声明', '连接状态', '来源'), [
        (p['device'], p['local_body_id'], p['external_body_id'], p['tap_id'], p['external_rail_id'],
         p['context_claim'], p['chain_status'], _source(p['association_source']))
        for p in _rows(body['paths'])])
    lines += [f"来源为最终快照 `{_show(run['final_snapshot_ref'])}` 的标注、连接与 body 记录。", '']
    return lines


def render_markdown(report: FrozenMap) -> bytes:
    run, validation = mapping(report['run']), mapping(report['validation'])
    manifest = mapping(report['manifest'])
    counts = mapping(report['check_counts'])
    planning, changes = mapping(report['planning']), mapping(report['changes'])
    inputs = mapping(report['inputs'])
    disposition = validation['aggregate_disposition']
    if disposition == 'requires_review':
        action = '外部验证按冻结策略延期，需人工复核下表列出的生产检查义务。'
    elif disposition == 'reject':
        action = '必需检查触发拒绝。请按失败检查的证据定位问题，更正后重新验证。'
    else:
        action = '各项检查的结论与原因见下表。'
    lines = [f"# {_show(report['cell'])} 运行报告", '',
             f"运行 `{_show(run['id'])}`。版本 **{_show(run['version'])}**，Stage 5 为 **{_show(run['status'])}**。"
             f"W029 验证结论为 **{_show(disposition)}**。", '',
             f"本地通过 {_show(counts.get('pass', 0))} 项、检查失败 {_show(counts.get('fail', 0))} 项、"
             f"执行错误 {_show(counts.get('error', 0))} 项，按策略延期 {_show(counts.get('deferred', 0))} 项。"
             + action, '',
             "报告文件的写入状态、字节数及摘要见本次 ReportingResult。"
             f"运行终态发布状态为 `{_show(report['terminal_publication'])}`。", '',
             '## 目标与无修改依据', '',
             '当前 FIN 取自最终快照，目标 FIN 取自冻结目标，两者按器件对照。', '']
    lines += _table(('器件', '当前 FIN', '目标 FIN', '当前值依据', '目标值依据', '规划观测'), [
        (d['name'], d['current_fin'], d['target_fin'], _source(d['current_source']),
         _source(d['target_source']), d['planning_observation_ref']) for d in _rows(report['devices'])])
    lines += [f"规划策略 `{_show(planning['policy'])}`，共有 {_show(planning['observations'])} 项观测，"
              f"目标差异 {_show(planning['differences'])}，候选选择 {_show(planning['candidate_selection'])}，"
              f"修复要求 {_show(planning['repair_requirements'])}。传播状态为 {_show(planning['propagation'])}。", '',
              f"ECO 链 `{_show(run['ordered_commit_ids'])}`。提交的变化数量为 "
              f"{_show(changes['committed'])}。派生变化 {_show(changes['derived'])}，"
              f"视图刷新 {_show(changes['view_refresh'])}。", '']
    lines += _checks(report, validation)
    lines += _coverage(report, run)
    lines += ['## 导出清单', '',
              f"清单 URI 为 `{_show(manifest['uri'])}`，SHA-256 为 `{_show(mapping(validation['manifest_ref'])['sha256'])}`。"
              '下列 URI 相对于 site 配置目录。', '']
    lines += _table(('类型', 'URI', '字节数', '实际 SHA-256'), [
        (o['type'], o['uri'], o['size_bytes'], o['actual_byte_sha256']) for o in _rows(manifest['objects'])])
    gds = mapping(inputs['gds'])
    generated = report['artifact_generation_time']
    lines += ['清单未记录产物生成时间。' if generated is None else f"清单记录的产物生成时间为 {_show(generated)}。", '',
              '## 输入与冻结记录', '',
              f"采集模式 `{_show(inputs['mode'])}`，工具 `{_show(inputs['tool_name'])}`，记录 `{_show(inputs['tool_ref'])}`。"
              f"命令 {_show(inputs['command'])}。{_show(inputs['command_note'])}", '']
    if 'provenance' in inputs:
        prov = mapping(inputs['provenance'])
        htool = mapping(prov['header_tool'])
        lsum = mapping(prov['limitations_summary'])
        lines += [
            f"证据来源分类 `{_show(prov['classification'])}`（技术包 `{_show(prov['tech_profile_id'])}` / `{_show(prov['tech_classification'])}`），"
            f"保证级别 `{_show(prov['assurance'])}`，LVS 状态 `{_show(prov['lvs_completion_status'])}`/`{_show(prov['lvs_match_status'])}`。",
            f"上游捕获工具 executed=`{_show(htool['executed'])}`，name=`{_show(htool['name'])}`，version=`{_show(htool['version'])}`；"
            f"限制声明 `{_show(prov['limitations_ref'])}`（tool_captured=`{_show(lsum['tool_captured'])}`，"
            f"real_tool_executed=`{_show(lsum['real_tool_executed'])}`，no_product_acceptance_claim=`{_show(lsum['no_product_acceptance_claim'])}`）。",
            '',
        ]
    lines += [f"技术包 {_show(inputs['tech_bundle'])}，坐标模型 {_show(inputs['coordinate_model'])}，"
              f"单位 {_show(inputs['coordinate_unit'])}。下表按输入 URI 和 SHA-256 查回 checkpoint 中的捕获。", '']
    lines += [f"源 GDS `{_source(gds['source'])}` 共 {_show(gds['record_count'])} 个本地图形。"
              f"包围框 (x_min, y_min, x_max, y_max) 为 ({_show(gds['bbox_source_ticks'])})，单位为源整数 tick。"
              f"每 tick 标称 {_show(gds['nominal_tick_metres'])} m，REAL8 解码值 {_show(gds['encoded_tick_metres'])} m。"
              f"几何见 `{_show(gds['geometry_ref'])}`，单位见 `{_source(gds['units_source'])}`。", '']
    lines += _table(('输入 URI', 'SHA-256'), [(f['uri'], f['sha256']) for f in _rows(inputs['files'])])
    lines += [f"验证记录的 SHA-256 为 `{_show(report['validation_sha256'])}`。"
              f"策略 `{_source(validation['policy_ref'])}` 的 SHA-256 为 "
              f"`{_show(mapping(validation['policy_ref'])['sha256'])}`。", '']
    lines += _table(('冻结记录', '引用'), [(key, value) for key, value in run.items() if key.endswith('_ref')])
    return _markdown_bytes('\n'.join(lines).rstrip() + '\n')
