"""Offline inventory of one site's INV inputs. Reads original bytes and never launches EDA."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import yaml


class FormLoader(yaml.SafeLoader):
    """Preserve written decimal values and dates in generated worksheets."""


def unique_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str) or key in result:
            raise ValueError(f"第 {key_node.start_mark.line + 1} 行字段名重复或非文本：{key!r}")
        result[key] = loader.construct_object(value_node, deep=True)
    return result


FormLoader.add_constructor("tag:yaml.org,2002:map", unique_mapping)
for tag in ("float", "timestamp"):
    FormLoader.add_constructor("tag:yaml.org,2002:" + tag, yaml.SafeLoader.construct_scalar)

TECH = {"drawn": "drawn.json", "derived": "derived.json", "physical": "physical.json",
        "formats": "formats.json", "coordinate": "layer-discretization.yaml", "rules": "rules.json"}
KINDS = ("instance_xref", "net_xref", "net_names", "device_info", "net_shapes")


def mapping(value, label):
    if not isinstance(value, dict):
        raise ValueError(f"{label} 应为字段表")
    return value


def rows(section, key):
    value = section.get(key, [])
    if not isinstance(value, list):
        raise ValueError(f"{key} 应为列表")
    return [mapping(row, f"{key}[{i}]") for i, row in enumerate(value)]


def inspect_form(form, base, output_base):
    missing, files, cache = [], [], {}
    sections = {s: mapping(form.get(s), s) for s in ("design", "query", *TECH)}
    design, query = sections["design"], sections["query"]

    def fields(obj, at, names):
        for name in names.split():
            value = obj.get(name)
            if value is None or value == [] or (isinstance(value, str) and not value.strip()):
                missing.append(f"{at}.{name}")

    def file_entry(value, at):
        if not isinstance(value, str) or not value.strip():
            missing.append(f"{at} 路径待填")
            return {"uri": None}
        path = (base / value).resolve()
        entry = {"uri": os.path.relpath(path, output_base)}
        if path not in cache:
            try:
                if not path.is_file():
                    raise ValueError("缺少普通文件")
                digest = hashlib.sha256()
                size = 0
                with path.open("rb") as reader:
                    for block in iter(lambda: reader.read(1024 * 1024), b""):
                        size += len(block)
                        digest.update(block)
                if not size:
                    raise ValueError("空文件")
                cache[path] = {"bytes": size, "sha256": digest.hexdigest()}
            except (OSError, ValueError) as e:
                cache[path] = {"error": str(e)}
        entry.update(cache[path])
        if "error" in entry:
            missing.append(f"{at}：{value}（{entry['error']}）")
        files.append({"field": at, **entry})
        return entry

    fields(design, "design", "layout_top source_top ordered_pins pdk_release library_release")
    gds = file_entry(design.get("gds"), "design.gds")
    cdl = file_entry(design.get("source_cdl"), "design.source_cdl")
    fields(query, "query", "run_id calibre_version runset_revision database_id lvs_completion lvs_match coordinate_unit")
    responses, kinds = [], set()
    for i, row in enumerate(rows(query, "responses")):
        at = f"query.responses[{i}]"
        kind = row.get("kind")
        if kind not in KINDS:
            raise ValueError(f"{at}.kind 应取 {', '.join(KINDS)}")
        kinds.add(kind)
        if kind in ("device_info", "net_shapes"):
            fields(row, at, "object")
        responses.append({"kind": kind, "object": row.get("object"), **file_entry(row.get("path"), at + ".path")})
    missing.extend("query.responses 缺少 " + kind for kind in KINDS if kind not in kinds)

    def check_rows(section, key, names):
        items = rows(sections[section], key)
        if not items:
            missing.append(f"{section}.{key} 待填")
        for i, item in enumerate(items):
            fields(item, f"{section}.{key}[{i}]", names)
        return items

    check_rows("drawn", "layers", "name element gds_layer datatype_or_texttype purpose role source_ref")
    check_rows("derived", "regions", "query_region drawn_layer meaning source_ref")
    check_rows("physical", "models", "polarity cdl_model terminal_order fin_or_width_parameter finger_parameter multiplicity_parameter source_ref")
    check_rows("physical", "connectors", "cut_layer lower_layer upper_layer source_ref")
    fin = mapping(sections["physical"].get("fin_geometry", {}), "physical.fin_geometry")
    fields(fin, "physical.fin_geometry", "width_nm pitch_nm first_centre_basis source_ref")
    fields(sections["formats"], "formats", "dbu_nm gds_elements_present hierarchy cdl_dialect_notes")
    fields(sections["coordinate"], "coordinate", "frame_origin_nm")
    axes = {"none": "", "1d_track": "index_axis first_centre_nm first_index last_index pitch_nm",
            "2d_cells": "x_offset_dbu x_pitch_dbu x_cells y_offset_dbu y_pitch_dbu y_cells"}
    for i, row in enumerate(check_rows("coordinate", "layers", "layer projection source_ref")):
        kind = row.get("projection")
        if kind is not None:
            if kind not in axes:
                raise ValueError(f"coordinate.layers[{i}].projection 应取 1d_track、2d_cells 或 none")
            fields(row, f"coordinate.layers[{i}]", axes[kind])
    check_rows("rules", "items", "family layer_or_pair manual_rule_id condition comparator value unit source_ref")

    return {"pending": missing, "files": files, "gds": gds, "cdl": cdl, "responses": responses}


def save(out, name, document):
    path = out / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".yaml":
        content = yaml.safe_dump(document, allow_unicode=True, sort_keys=False)
    else:
        content = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    path.write_text(content, encoding="utf-8")


def write_packet(out, form, data):
    out.mkdir(parents=True, exist_ok=False)
    state = "partial" if data["pending"] else "listed_fields_present"
    save(out, "inventory.json", {"scope": "field_presence_and_file_bytes_only", "status": state,
         "pending": data["pending"], "files": data["files"]})
    save(out, "analysis.json", {"schema_version": "layauto-cell-analysis-request/1", "purpose": "local_readonly",
         "mode": "calibre", "inputs": {"gds": data["gds"]["uri"], "source_cdl": data["cdl"]["uri"],
         "query_header": "query/local-header.json"}, "tech_ref": "tech.json", "limitation_ref": "limitations.json",
         "external_body": {"kind": "not_selected"}})
    save(out, "limitations.json", {"scope": "single_cell_site_intake", "external_body": "not_selected",
         "parent_global_connection": "unknown", "layauto_production_validation": "not_run"})
    save(out, "tech.json", {"worksheet": True, "pdk_release": form["design"].get("pdk_release"),
         "owners": {key: {"path": "tech/" + name} for key, name in TECH.items()}})
    for key, name in TECH.items():
        save(out, "tech/" + name, form[key])
    query = form["query"]
    design = form["design"]
    save(out, "query/local-header.json", {"worksheet": True, "status": state,
         "capture": {key: value for key, value in query.items() if key not in ("responses", "dialect_notes")},
         "design": {key: value for key, value in design.items() if key not in ("gds", "source_cdl")},
         "layout": data["gds"], "source_netlist": data["cdl"], "raw": data["responses"]})
    save(out, "query/requests.json", {"worksheet": True, "responses": data["responses"]})
    save(out, "query/dialect.json", {"worksheet": True, "calibre_version": query.get("calibre_version"),
         "unit": query.get("coordinate_unit"), "notes": query.get("dialect_notes")})


def main():
    parser = argparse.ArgumentParser(description="核对 INV 现场资料的填写情况、原件路径和摘要")
    parser.add_argument("--form", type=Path, default=Path(__file__).resolve().with_name("现场输入.yaml"))
    parser.add_argument("--out", type=Path, help="将当前资料与缺项写入一个新目录；默认仅显示结果")
    args = parser.parse_args()
    form_path = args.form.resolve()
    out = args.out.resolve() if args.out else None
    try:
        form = mapping(yaml.load(form_path.read_text(encoding="utf-8"), Loader=FormLoader), "根")
        data = inspect_form(form, form_path.parent, out or form_path.parent)
        if out is not None:
            write_packet(out, form, data)
    except (OSError, ValueError, TypeError, yaml.YAMLError) as exc:
        print(f"无法完成资料检查：{exc}", file=sys.stderr)
        return 1
    total = len(data["files"])
    found = sum("sha256" in e for e in data["files"])
    print(f"已读取文件引用 {found}/{total}；待补项 {len(data['pending'])}。检查范围：字段、文件及摘要。")
    for item in data["pending"]:
        print("  - " + item)
    if out is not None:
        print(f"现场资料清单：{out / 'inventory.json'}")
    return 2 if data["pending"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
