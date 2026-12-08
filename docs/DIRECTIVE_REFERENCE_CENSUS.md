# Scenario directive reference census

## Corpus boundary

This census covers the **57 decoded original .isn scenarios** supplied with the project. It counts active directive lines only; comment lines and ordinary dialogue lines are excluded. Payload signatures record reference-token kinds and their order. They do not prove that the engine rejects unobserved values or alternative forms.

- Active directive lines: **5,821**
- Distinct spellings: **53**
- Distinct reference names observed in active directives: $attr, $flag, $hit, $item, $pilot, $pos, $region, $time, $unit, $weapon.
- Unknown payload text is retained by tools/scenario_parser.py; this census is not used to rewrite or normalize original files.

## Directive frequency and observed reference signatures

[no refs] means the line carries a raw atom/string, is empty, or is a control/metadata expression without a $...(…) reference. Raw payload classes are described in the next section.

| Directive | Occurrences | Observed reference signature / form |
|---|---:|---|
| #addvis | 19 | [no refs] — resource-name atom |
| #appear | 1,308 | $unit 1,293; $pilot 15 |
| #attack | 10 | $unit $unit $weapon $hit 10 |
| #bgm | 53 | [no refs] — two-digit BGM symbol |
| #bluewing | 99 | $pos 99 |
| #board | 2 | $unit $pilot 2 |
| #break | 10 | [no refs] — empty |
| #changemf | 1 | [no refs] — Stage identifier |
| #changemi | 1 | [no refs] — Stage identifier |
| #delete | 12 | $flag 12 |
| #depart | 4 | $pilot 4 |
| #disappear | 48 | $unit 48 |
| #dismount | 4 | $pilot 4 |
| #earn | 45 | $item 10; $item $item 10; four items 24; five items 1 |
| #else | 68 | [no refs] — empty branch marker |
| #elseif | 30 | $flag 19; $pilot 6; $unit 2; $flag $unit $attr 3 |
| #endchaat | 1 | [no refs] — unresolved one-off spelling |
| #endchat | 156 | [no refs] — empty |
| #endif | 258 | [no refs] — empty branch terminator |
| #enhance | 1 | $unit 1 |
| #explode | 5 | $unit 5 |
| #fieldexplode | 1 | $pos 1 |
| #finalstage | 1 | [no refs] — empty |
| #flash | 25 | [no refs] — empty or raw color atom (red observed) |
| #gostage | 94 | [no refs] — Stage identifier or end |
| #if | 258 | Reference-based boolean expression; multiple reference signatures |
| #ignite | 43 | $unit 42; $pilot 1 |
| #join | 21 | $pilot 21 |
| #lose | 57 | [no refs] — human-readable condition string |
| #mapfield | 53 | [no refs] — Stage/map identifier |
| #mapimage | 53 | [no refs] — Stage/map identifier |
| #messagebox | 33 | $region 33 |
| #mount | 882 | $unit $pilot 882 |
| #move | 9 | $unit $pos 5; $unit $unit 4 |
| #movebluewing | 58 | $pos 58 |
| #optimus | 1 | $unit 1 |
| #outburst | 9 | $unit 9 |
| #place | 1 | $unit $unit 1 |
| #playsound | 6 | [no refs] — sound-name atom |
| #prompt | 10 | [no refs] — Pilot-name atom |
| #resurrect | 4 | $unit 4 |
| #retreat | 9 | [no refs] — empty |
| #save | 71 | $flag 71 |
| #set | 1,461 | Target $unit or $pilot, with varying optional $pos, $attr, $item, and other references |
| #showtitle | 1 | [no refs] — empty |
| #stage | 54 | [no refs] — human-readable stage title |
| #subvis | 18 | [no refs] — empty |
| #transition | 36 | [no refs] — empty |
| #upgrade | 2 | $unit 2 |
| #visual | 31 | $pos $pos $time 31 |
| #wait | 13 | $time 13 |
| #when | 317 | $unit $unit 202; $unit 69; $time 29; $pilot $unit 8; $unit $pilot 7; $unit $region 2 |
| #win | 54 | [no refs] — human-readable condition string |
| **Total** | **5,821** | **53 spellings** |

## Raw payload classes without references

The reference signature is not the whole payload grammar. The following raw payload categories are also observed:

| Category | Directives | Observed form |
|---|---|---|
| Stage metadata | #stage: | Plain human-readable stage title |
| Map metadata | #mapimage:, #mapfield: | Stage/map identifier |
| Audio metadata | #bgm: | Two-digit symbolic identifier: 02, 05, 06, 07, 08, 09, 10 |
| End-state metadata | #win:, #lose: | Human-readable prose, not a fully specified executable predicate grammar |
| Stage control | #gostage, #changemf, #changemi | Stage identifier; #gostage also uses end |
| Visual asset request | #addvis | Resource filename atom; these names are cross-indexed in the asset inventory |
| Audio request | #playsound | One of six observed names: Tianerx_Init, Tianerx_Appear, Tianerx_Bump, Scream, Explode, Shoot |
| Choice prompt | #prompt | Luke or Tiana |
| Optional flash color | #flash | Empty payload or red |
| Empty/control markers | #break, #endchat, #endif, #finalstage, #retreat, #showtitle, #subvis, #transition | Empty payload in the observed corpus |

The values above describe only the supplied corpus. They are not a declaration that all other values are rejected by the original interpreter. The NIB image-reference list is in ASSET_REFERENCE_INDEX.md; the actual media bytes are absent from the source archive.

## Typed forms and detailed semantics

See SCENARIO_FORMAT.md for section/line grammar, speaker and choice line structure, and typed reference shapes. See SCRIPT_SEMANTICS.md for native handler evidence, #set attribute types, compound movement-pattern values, event predicate matching, and conditional evaluation.

In particular:

- $hit(n) is the fourth #attack reference and is passed as the native damage: argument; it is not a Boolean hit flag.
- $time(n) is an integer-like operand, but its unit/meaning is consumer-specific. Do not globally convert it to milliseconds.
- $region(x y width height) is four integer coordinates/sizes.
- #set attribute values are typed by the attribute, not by the $attr reference itself; unknown attributes/values remain raw.
- #when predicates foughtwithdb and isdestoryed are one-off misspellings with no matching native collector token; they are not aliased to the supported names.
- #endchaat is a one-off spelling with no verified handler and is preserved as-is.

## Reproducibility

The directive counts and reference signatures can be regenerated by parsing all decoded UTF-8 scenario files with tools/scenario_parser.py and grouping Directive.name and its REFERENCE tokens. Run the existing inventory tools:

~~~bash
python tools/analyze_scenarios.py path/to/decoded
python tools/parse_scenarios.py path/to/decoded --strict
python tools/inspect_semantics.py path/to/decoded --strict
~~~

Do not commit decoded dialogue or full scenario text to Git.