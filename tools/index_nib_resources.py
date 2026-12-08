#!/usr/bin/env python3
"""Index explicit image placeholders in compiled UIKit NIBArchive files."""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path
import struct

MAGIC = b"NIBArchive"
VALUE_TYPES = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10}


def read_varint(data: bytes, offset: int) -> tuple[int, int]:
    """Decode low-group-first 7-bit integer; bit 7 set marks the final byte."""
    value = 0
    shift = 0
    start = offset
    while True:
        if offset >= len(data):
            raise ValueError(f"truncated varint at offset {offset}")
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if byte & 0x80:
            return value, offset
        shift += 7
        if shift > 28:
            raise ValueError(f"varint exceeds 32 bits at offset {start}")


def parse_nib(data: bytes) -> dict[str, object]:
    if not data.startswith(MAGIC) or len(data) < 50:
        raise ValueError("invalid or truncated NIBArchive")
    (major, minor, object_count, objects_offset, key_count, keys_offset,
     value_count, values_offset, class_count, classes_offset) = struct.unpack_from("<10i", data, 10)
    offset = 50
    if offset != objects_offset:
        raise ValueError(f"objects offset mismatch: {offset} != {objects_offset}")

    objects = []
    for _ in range(object_count):
        class_index, offset = read_varint(data, offset)
        first_value, offset = read_varint(data, offset)
        count, offset = read_varint(data, offset)
        objects.append((class_index, first_value, count))
    if offset != keys_offset:
        raise ValueError(f"keys offset mismatch: {offset} != {keys_offset}")

    keys = []
    for _ in range(key_count):
        size, offset = read_varint(data, offset)
        end = offset + size
        if end > len(data):
            raise ValueError("truncated key")
        keys.append(data[offset:end].decode("utf-8"))
        offset = end
    if offset != values_offset:
        raise ValueError(f"values offset mismatch: {offset} != {values_offset}")

    values = []
    for _ in range(value_count):
        key_index, offset = read_varint(data, offset)
        if offset >= len(data):
            raise ValueError("missing value type")
        tag = data[offset]
        offset += 1
        if tag not in VALUE_TYPES:
            raise ValueError(f"unknown value type {tag}")
        if tag == 0:
            value = data[offset]
            offset += 1
        elif tag == 1:
            value, = struct.unpack_from("<h", data, offset)
            offset += 2
        elif tag in (2, 10):
            value, = struct.unpack_from("<i", data, offset)
            offset += 4
        elif tag == 3:
            value, = struct.unpack_from("<q", data, offset)
            offset += 8
        elif tag in (4, 5):
            value = tag == 4
        elif tag == 6:
            value, = struct.unpack_from("<f", data, offset)
            offset += 4
        elif tag == 7:
            value, = struct.unpack_from("<d", data, offset)
            offset += 8
        elif tag == 8:
            size, offset = read_varint(data, offset)
            end = offset + size
            if end > len(data):
                raise ValueError("truncated DATA value")
            value = data[offset:end]
            offset = end
        else:
            value = None
        values.append((key_index, tag, value))
    if offset != classes_offset:
        raise ValueError(f"class table offset mismatch: {offset} != {classes_offset}")

    classes = []
    for _ in range(class_count):
        name_size, offset = read_varint(data, offset)
        extras_count, offset = read_varint(data, offset)
        offset += extras_count * 4
        end = offset + name_size
        if end > len(data):
            raise ValueError("truncated class name")
        raw_name = data[offset:end]
        offset = end
        if not raw_name or raw_name[-1] != 0:
            raise ValueError("class name is not NUL terminated")
        classes.append(raw_name[:-1].decode("utf-8"))
    if offset != len(data):
        raise ValueError(f"trailing bytes after NIBArchive: {len(data) - offset}")
    return {"version": (major, minor), "objects": objects, "keys": keys,
            "values": values, "classes": classes}


def properties(archive: dict[str, object], object_index: int) -> dict[str, tuple[int, object]]:
    class_index, first_value, count = archive["objects"][object_index]
    result = {}
    for value_index in range(first_value, first_value + count):
        key_index, tag, value = archive["values"][value_index]
        result[archive["keys"][key_index]] = (tag, value)
    return result


def resolve_string(archive: dict[str, object], object_index: int) -> str | None:
    class_index, _, _ = archive["objects"][object_index]
    if archive["classes"][class_index] not in {"NSString", "NSMutableString"}:
        return None
    props = properties(archive, object_index)
    for key in ("NS.bytes", "NS.string"):
        tag, value = props.get(key, (-1, None))
        if tag == 8 and isinstance(value, bytes):
            try:
                return value.decode("utf-8")
            except UnicodeDecodeError:
                return None
    return None


def build_rows(nib_dir: Path, resource_inventory: Path | None = None):
    inventory = set()
    if resource_inventory is not None:
        inventory = {line.strip() for line in resource_inventory.read_text(encoding="utf-8").splitlines() if line.strip()}
    rows = []
    totals = Counter()
    failures = []
    for nib_path in sorted(nib_dir.glob("*.nib")):
        try:
            archive = parse_nib(nib_path.read_bytes())
        except Exception as exc:
            failures.append(f"{nib_path.name}: {exc}")
            continue
        totals["nib_files"] += 1
        totals["objects"] += len(archive["objects"])
        totals["key_records"] += len(archive["keys"])
        totals["value_records"] += len(archive["values"])
        totals["class_name_records"] += len(archive["classes"])
        for placeholder_index, (class_index, _, _) in enumerate(archive["objects"]):
            if archive["classes"][class_index] != "UIImageNibPlaceholder":
                continue
            tag, string_ref = properties(archive, placeholder_index).get("UIResourceName", (-1, None))
            if tag != 10 or not isinstance(string_ref, int) or not 0 <= string_ref < len(archive["objects"]):
                continue
            filename = resolve_string(archive, string_ref)
            if filename is None:
                continue
            consumers = []
            for consumer_index, (consumer_class_index, _, _) in enumerate(archive["objects"]):
                for key, (consumer_tag, value) in properties(archive, consumer_index).items():
                    if consumer_tag == 10 and value == placeholder_index:
                        consumer_class = archive["classes"][consumer_class_index]
                        consumers.append(f"{consumer_index}:{consumer_class}:{key}")
            rows.append({
                "nib_file": nib_path.name,
                "placeholder_object": str(placeholder_index),
                "resource_filename": filename,
                "consumer_edges": ";".join(consumers),
                "consumer_count": str(len(consumers)),
                "in_resource_name_inventory": "yes" if not inventory or filename in inventory else "no",
            })
            totals["resource_placeholders"] += 1
            totals["consumer_edges"] += len(consumers)
    totals["unique_resource_names"] = len({row["resource_filename"] for row in rows})
    totals["nibs_with_resources"] = len({row["nib_file"] for row in rows})
    if failures:
        raise ValueError("NIB parse failures:\\n" + "\\n".join(failures))
    return rows, totals


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nib_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--resource-inventory", type=Path)
    args = parser.parse_args()
    rows, totals = build_rows(args.nib_dir, args.resource_inventory)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = ["nib_file", "placeholder_object", "resource_filename",
              "consumer_edges", "consumer_count", "in_resource_name_inventory"]
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    for key, value in sorted(totals.items()):
        print(f"{key}: {value}")
    print(f"output: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
