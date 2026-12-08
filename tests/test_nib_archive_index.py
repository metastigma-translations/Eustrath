from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from tools.index_nib_resources import build_rows, parse_nib, resolve_string


def varint(value: int) -> bytes:
    parts = []
    while value > 0x7F:
        parts.append(value & 0x7F)
        value >>= 7
    parts.append(value | 0x80)
    return bytes(parts)


def minimal_nib() -> bytes:
    objects = b"".join((
        varint(0) + varint(0) + varint(1),
        varint(1) + varint(1) + varint(1),
        varint(2) + varint(2) + varint(1),
    ))
    keys = b"".join(varint(len(x)) + x for x in (b"UIResourceName", b"NS.bytes", b"UIImage"))
    values = b"".join((
        varint(0) + bytes((10,)) + struct.pack("<i", 1),
        varint(1) + bytes((8,)) + varint(len(b"Tiny.png")) + b"Tiny.png",
        varint(2) + bytes((10,)) + struct.pack("<i", 0),
    ))
    classes = b"".join(
        varint(len(name) + 1) + varint(0) + name + bytes((0,))
        for name in (b"UIImageNibPlaceholder", b"NSString", b"UIImageView")
    )
    obj_off = 50
    key_off = obj_off + len(objects)
    value_off = key_off + len(keys)
    class_off = value_off + len(values)
    header = struct.pack("<10i", 1, 9, 3, obj_off, 3, key_off, 3, value_off, 3, class_off)
    return b"NIBArchive" + header + objects + keys + values + classes


class NIBArchiveIndexTests(unittest.TestCase):
    def test_reads_version_tables_and_string_reference(self) -> None:
        archive = parse_nib(minimal_nib())
        self.assertEqual(archive["version"], (1, 9))
        self.assertEqual(len(archive["objects"]), 3)
        self.assertEqual(resolve_string(archive, 1), "Tiny.png")

    def test_builds_placeholder_and_consumer_index(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "Tiny.nib").write_bytes(minimal_nib())
            inventory = root / "resources.txt"
            inventory.write_text("Tiny.png" + chr(10), encoding="utf-8")
            rows, totals = build_rows(root, inventory)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["resource_filename"], "Tiny.png")
        self.assertEqual(rows[0]["consumer_edges"], "2:UIImageView:UIImage")
        self.assertEqual(rows[0]["consumer_count"], "1")
        self.assertEqual(rows[0]["in_resource_name_inventory"], "yes")
        self.assertEqual(totals["nib_files"], 1)
        self.assertEqual(totals["resource_placeholders"], 1)

    def test_rejects_bad_magic_and_table_offsets(self) -> None:
        with self.assertRaises(ValueError):
            parse_nib(b"not a nib")
        broken = bytearray(minimal_nib())
        struct.pack_into("<i", broken, 10 + 3 * 4, 51)
        with self.assertRaisesRegex(ValueError, "objects offset mismatch"):
            parse_nib(bytes(broken))


if __name__ == "__main__":
    unittest.main()
