"""Generate typed Dart API models directly from FastAPI's /v1/openapi.json schema."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
MOBILE_OUT = REPO_ROOT / "mobile" / "lib" / "core" / "network" / "generated" / "drapeai_api_models.dart"


def _dart_type(prop_schema: dict[str, Any], schemas: dict[str, Any]) -> tuple[str, bool]:
    """Return (dart_type, is_nullable) for an OpenAPI 3.1 property schema."""
    if "$ref" in prop_schema:
        ref_name = prop_schema["$ref"].split("/")[-1]
        return ref_name, False

    if "anyOf" in prop_schema:
        variants = prop_schema["anyOf"]
        nullable = any(v.get("type") == "null" for v in variants)
        non_null = [v for v in variants if v.get("type") != "null"]
        if len(non_null) == 1:
            base_type, _ = _dart_type(non_null[0], schemas)
            return base_type, nullable
        return "dynamic", nullable

    schema_type = prop_schema.get("type")
    if schema_type == "string":
        return "String", False
    if schema_type == "integer":
        return "int", False
    if schema_type == "number":
        return "double", False
    if schema_type == "boolean":
        return "bool", False
    if schema_type == "array":
        item_type, _ = _dart_type(prop_schema.get("items", {}), schemas)
        return f"List<{item_type}>", False
    if schema_type == "object":
        return "Map<String, dynamic>", False
    return "dynamic", False


def _to_camel(snake: str) -> str:
    parts = snake.split("_")
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


def _parse_expr(field_json_key: str, prop_schema: dict[str, Any], schemas: dict[str, Any], nullable: bool) -> str:
    raw = f"json['{field_json_key}']"
    if "$ref" in prop_schema:
        ref_name = prop_schema["$ref"].split("/")[-1]
        return f"{raw} == null ? null : {ref_name}.fromJson({raw} as Map<String, dynamic>)" if nullable else f"{ref_name}.fromJson({raw} as Map<String, dynamic>)"

    if "anyOf" in prop_schema:
        non_null = [v for v in prop_schema["anyOf"] if v.get("type") != "null"]
        if len(non_null) == 1:
            inner = _parse_expr(field_json_key, non_null[0], schemas, nullable)
            return inner

    t = prop_schema.get("type")
    if t == "string":
        return f"{raw} as String?" if nullable else f"{raw} as String"
    if t == "integer":
        return f"({raw} as num?)?.toInt()" if nullable else f"({raw} as num).toInt()"
    if t == "number":
        return f"({raw} as num?)?.toDouble()" if nullable else f"({raw} as num).toDouble()"
    if t == "boolean":
        return f"{raw} as bool?" if nullable else f"{raw} as bool"
    if t == "array":
        items = prop_schema.get("items", {})
        if "$ref" in items:
            ref_name = items["$ref"].split("/")[-1]
            mapper = f"({raw} as List<dynamic>).map((e) => {ref_name}.fromJson(e as Map<String, dynamic>)).toList()"
            return f"{raw} == null ? null : {mapper}" if nullable else f"{raw} == null ? const [] : {mapper}"
        item_t, _ = _dart_type(items, schemas)
        if item_t == "String":
            mapper = f"({raw} as List<dynamic>).map((e) => e as String).toList()"
            return f"{raw} == null ? null : {mapper}" if nullable else f"{raw} == null ? const [] : {mapper}"
        if item_t == "double":
            mapper = f"({raw} as List<dynamic>).map((e) => (e as num).toDouble()).toList()"
            return f"{raw} == null ? null : {mapper}" if nullable else f"{raw} == null ? const [] : {mapper}"
        if item_t == "int":
            mapper = f"({raw} as List<dynamic>).map((e) => (e as num).toInt()).toList()"
            return f"{raw} == null ? null : {mapper}" if nullable else f"{raw} == null ? const [] : {mapper}"
        if item_t == "Map<String, dynamic>":
            mapper = f"({raw} as List<dynamic>).map((e) => Map<String, dynamic>.from(e as Map)).toList()"
            return f"{raw} == null ? null : {mapper}" if nullable else f"{raw} == null ? const [] : {mapper}"
        return f"{raw} as List<dynamic>?" if nullable else f"({raw} as List<dynamic>? ?? const [])"
    if t == "object":
        return f"{raw} as Map<String, dynamic>?" if nullable else f"({raw} as Map<String, dynamic>? ?? const {{}})"
    return raw


def generate_dart_models() -> str:
    sys.path.insert(0, str(BACKEND_DIR))
    from app.core.config import Settings
    from app.main import create_app

    app = create_app(Settings(environment="test", llm_provider="mock", storage_backend="local", task_execution_mode="local_async"))
    spec = app.openapi()
    schemas: dict[str, Any] = spec.get("components", {}).get("schemas", {})

    lines: list[str] = [
        "// GENERATED CODE - DO NOT MODIFY BY HAND.",
        "// Source: FastAPI /v1/openapi.json via infra/scripts/generate_openapi_client.py",
        "",
        "// ignore_for_file: public_member_api_docs, sort_constructors_first, camel_case_types",
        "",
    ]

    for name in sorted(schemas.keys()):
        schema = schemas[name]
        if schema.get("type") != "object":
            continue
        props: dict[str, Any] = schema.get("properties", {})
        required = set(schema.get("required", []))
        if not props:
            continue

        lines.append(f"class {name} {{")
        fields_meta: list[tuple[str, str, str, bool, dict[str, Any]]] = []
        for prop_name, prop_schema in props.items():
            dart_t, is_nullable = _dart_type(prop_schema, schemas)
            if prop_name not in required:
                is_nullable = True
            camel = _to_camel(prop_name)
            suffix = "?" if is_nullable and dart_t != "dynamic" else ""
            lines.append(f"  final {dart_t}{suffix} {camel};")
            fields_meta.append((prop_name, camel, dart_t, is_nullable, prop_schema))

        lines.append("")
        lines.append(f"  const {name}({{")
        for _, camel, _, is_nullable, _ in fields_meta:
            req_kw = "" if is_nullable else "required "
            lines.append(f"    {req_kw}this.{camel},")
        lines.append("  });")
        lines.append("")
        lines.append(f"  factory {name}.fromJson(Map<String, dynamic> json) {{")
        lines.append(f"    return {name}(")
        for prop_name, camel, _, is_nullable, prop_schema in fields_meta:
            expr = _parse_expr(prop_name, prop_schema, schemas, is_nullable)
            lines.append(f"      {camel}: {expr},")
        lines.append("    );")
        lines.append("  }")
        lines.append("}")
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Verify committed Dart models match OpenAPI schema.")
    args = parser.parse_args()

    rendered = generate_dart_models()
    if args.check:
        if not MOBILE_OUT.exists():
            print(f"Missing generated file: {MOBILE_OUT}")
            return 1
        current = MOBILE_OUT.read_text(encoding="utf-8")
        if current != rendered:
            print("OpenAPI Dart models are out of date. Run: python infra/scripts/generate_openapi_client.py")
            return 1
        print("OpenAPI Dart models match /v1/openapi.json cleanly.")
        return 0

    MOBILE_OUT.parent.mkdir(parents=True, exist_ok=True)
    MOBILE_OUT.write_text(rendered, encoding="utf-8")
    print(f"Generated {MOBILE_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
