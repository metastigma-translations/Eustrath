# Field-map format — original .fd files

## File-level format

The supplied 55 `.fd` files are UTF-8-compatible ASCII text grids. Each nonempty line is one map row; cells are separated by one or more whitespace characters. Every cell is exactly two ASCII alphanumeric characters. Rows in one file have equal cell counts. The files have no separate dimensions header: width is the number of tokens in a row and height is the number of nonempty rows.

The parser ignores blank/whitespace-only lines. It does not silently repair malformed cells, ragged rows, or unknown field codes.

Full-corpus validation of the original files:

| Measure | Result |
|---|---:|
| Map files | 55 |
| Total cells | 58,850 |
| Distinct codes used by maps | 33 |
| Rectangular maps | 55 / 55 |
| Invalid token/row-width errors | 0 |

Observed width × height distribution:

| Width × height | Files |
|---|---:|
| 20 × 40 | 3 |
| 25 × 30 | 1 |
| 25 × 35 | 4 |
| 25 × 40 | 2 |
| 30 × 30 | 15 |
| 30 × 35 | 1 |
| 35 × 25 | 8 |
| 35 × 30 | 1 |
| 40 × 20 | 3 |
| 40 × 25 | 2 |
| 40 × 30 | 2 |
| 40 × 40 | 13 |

## Short-code to native fieldType mapping

A two-character map token is a short name, not a native integer. The Objective-C `FieldInfoController.cellTypeOfShortName:` mapping (recovered as `tools.field_info.FIELD_TYPE_BY_SHORT_NAME`) assigns the 37 `DLFieldInfoTable` records to zero-based native `fieldType` IDs. The 55 maps use 33 of those 37 names. Unused table records are still part of the native format and are not deleted from the table.

The three movement-cost columns are in Walk, Hover, Fly order. `Map.visitCell:direction:mobility:movementType:` selects the column using the Unit's movement type; these values feed movement/path calculation and are not tile graphics or pixel coordinates.

| fieldType ID | Code | Resource/display name | Walk | Hover | Fly | Used in maps |
|---:|---|---|---:|---:|---:|---|
| 0 | `nl` | Null | 255 | 255 | 255 | no |
| 1 | `pl` | Plain | 1 | 1 | 1 | yes |
| 2 | `hl` | Hill | 2 | 1 | 1 | yes |
| 3 | `wo` | Wood | 2 | 1 | 1 | yes |
| 4 | `fr` | Forest | 2 | 2 | 1 | yes |
| 5 | `wd` | Wilderness | 1 | 1 | 1 | yes |
| 6 | `pt` | Pit | 3 | 2 | 1 | yes |
| 7 | `l1` | LakeShallow | 2 | 1 | 1 | yes |
| 8 | `l2` | LakeMid | 3 | 2 | 1 | yes |
| 9 | `l3` | LakeDeep | 4 | 2 | 1 | yes |
| 10 | `r1` | RiverShallow | 3 | 2 | 1 | yes |
| 11 | `r2` | RiverDeep | 4 | 2 | 1 | yes |
| 12 | `ws` | Waterside | 1 | 1 | 1 | yes |
| 13 | `rk` | Rock | 3 | 2 | 1 | yes |
| 14 | `bd` | Building | 2 | 1 | 1 | yes |
| 15 | `fm` | Farm | 2 | 1 | 1 | no |
| 16 | `fa` | Fortress | 1 | 1 | 1 | yes |
| 17 | `rp` | Rampart | 2 | 2 | 1 | yes |
| 18 | `ob` | Object | 4 | 3 | 1 | yes |
| 19 | `rd` | Road | 1 | 1 | 1 | yes |
| 20 | `v1` | SnowMountLow | 2 | 2 | 1 | yes |
| 21 | `v2` | SnowMountHigh | 3 | 3 | 1 | yes |
| 22 | `cr` | Crater | 5 | 3 | 1 | yes |
| 23 | `m1` | MountLow | 2 | 2 | 1 | yes |
| 24 | `m2` | MountHigh | 3 | 3 | 1 | yes |
| 25 | `fg` | Fog | 2 | 1 | 1 | yes |
| 26 | `s1` | SnowLow | 1 | 1 | 1 | yes |
| 27 | `s2` | SnowHigh | 2 | 1 | 1 | yes |
| 28 | `ic` | Ice | 2 | 1 | 1 | yes |
| 29 | `cf` | Cliff | 128 | 128 | 1 | yes |
| 30 | `sp` | Slope | 2 | 2 | 1 | yes |
| 31 | `w1` | SwampShallow | 4 | 2 | 1 | yes |
| 32 | `w2` | SwampDeep | 128 | 3 | 1 | yes |
| 33 | `ff` | ForestFog | 2 | 2 | 1 | yes |
| 34 | `ds` | Desert | 2 | 2 | 1 | no |
| 35 | `op` | OuterPlane | 1 | 1 | 1 | yes |
| 36 | `--` | Enemy Place | 255 | 255 | 255 | no |

The `255` / `128` values are the raw native movement-cost entries. This format note does not reinterpret their downstream blocking/penalty behavior; that belongs to the mobility/pathfinding logic. The remaining seven signed 16-bit words in each 0x20-byte `DLFieldInfoTable` record are retained in `FieldInfo.raw_values` but are intentionally not assigned guessed names here.

## Implementation and validation

- `tools.validate_maps.parse_map_text` verifies two-character ASCII alphanumeric tokens, nonempty maps and a uniform row width.
- `tools.validate_maps.parse_field_type_grid` resolves every token to a native fieldType ID and produces a row-major tuple suitable for `tools.mobility_map.build_mobility_map(...)`.
- `tests/test_validate_maps.py` covers rectangular parsing, native ID resolution, blank lines, ragged rows, bad tokens, empty maps and unknown native codes.

Reproduce the corpus summary with:

~~~bash
python tools/validate_maps.py path/to/extracted/maps
~~~

The JSON report includes each map's dimensions and tile counts plus global dimensions, total cells and distinct-code totals. The original `.fd` files are external source material and are not copied into Git.
