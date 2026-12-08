# Scenario format — first structural specification

This document records only syntax observed in the 57 decoded scenario files from the supplied archive. It is not a complete specification of runtime behavior. The parser intentionally preserves unknown commands and all dialogue text instead of guessing at their meaning. The full frequency/reference-shape census for all 53 observed directive spellings (5,821 active lines) is in [DIRECTIVE_REFERENCE_CENSUS.md](DIRECTIVE_REFERENCE_CENSUS.md).

## File structure

A scenario is a line-oriented UTF-8 text file. The observed files are composed of labelled blocks:

~~~text
<begin header>
#stage: ...
#mapimage: ...
#mapfield: ...
#bgm: ...
#win: ...
#lose: ...
<end header>

<begin 1>
# ... commands ...
Speaker-expression: dialogue text
<end 1>
~~~

The example is schematic and does not reproduce an original dialogue passage.

The syntax observed across the archive includes 516 matched <begin LABEL> / <end LABEL> pairs. Labels include header, numeric event labels (1 through 29, plus 100 and 999), startintermission, endintermission, and gameending. The parser reports mismatched, orphaned, nested, or unclosed section boundaries.

A section opener may have a trailing semicolon comment containing a human-readable event annotation, for example a commented #when ... go N expression. This annotation is not an executable command.

## Comments and disabled lines

A line whose first non-whitespace character is ; is disabled/commented out. Such lines may contain old commands, old section markers, or dialogue. They are preserved as comment nodes but are not parsed as active instructions.

On an active command line, the first semicolon outside balanced parentheses and quoted strings begins an inline comment. Semicolons inside a reference argument or quoted string are not treated as comments.

## Directives

Active directives begin with #, followed by a directive name. The payload is retained as source text and additionally tokenized into references, quoted strings, punctuation, and ordinary atoms.

A colon immediately after a directive name is used by the observed metadata declarations stage, mapimage, mapfield, bgm, win, and lose. A colon elsewhere in a command payload is not automatically a header delimiter: #if predicates use colons between tests.

The 53 distinct directive spellings observed are:

~~~text
addvis appear attack bgm bluewing board break changemf changemi
delete depart disappear dismount earn else elseif endchaat endchat endif
enhance explode fieldexplode finalstage flash gostage if ignite join lose
mapfield mapimage messagebox mount move movebluewing optimus outburst place
playsound prompt resurrect retreat save set showtitle stage subvis transition
upgrade visual wait when win
~~~

The observed spelling endchaat occurs once. The parser does not silently rewrite it to endchat; whether it is an original typo or a meaningful legacy token is not yet established.

## References and predicates

Command payloads contain reference expressions of the form $name(argument). The command lexer recognizes the following reference names in active directives:

~~~text
$attr(...) $flag(...) $hit(...) $item(...) $pilot(...)
$pos(...) $region(...) $time(...) $unit(...) $weapon(...)
~~~

Arguments are retained as text. For example, $attr(movepattern=specificregion 6 25 2 2) is one reference token; its inner syntax is not yet interpreted as a typed value.

The if family is structurally nested:

- #if opens a conditional block.
- #elseif introduces another branch.
- #else introduces the fallback branch.
- #endif closes the block.

Across the 57 files, 258 if and 258 endif directives were found, along with 30 elseif and 68 else directives. The parser verifies nesting and reports orphaned, duplicate, or misplaced branch directives. It does not evaluate predicates.

#when directives include event predicates and a go N target. There are 317 active directives across 57 decoded scenario files. The seven predicates actually used with native spellings are `provokedwith`, `isdestroyed`, `killing`, `timeelapsed`, `foughtwith`, `attacked`, and `moved`; two one-off spellings (`foughtwithdb` in Stage09 and `isdestoryed` in Stage61) have no matching token or collector in the original executable and are retained as unsupported rather than aliased. The six wildcard Unit values in active expressions are `any-enemy`, `any-ally`, `any-allies`, `any-Sniper`, `all-enemies`, and `all-allies`; matching semantics are documented in `SCRIPT_SEMANTICS.md`. A structural cross-reference scan finds a target 2 with no matching active numeric section in Stage43 and Stage46; this is recorded as a data observation, not automatically treated as an error because the original runtime's fallback behavior is not known.

## Typed reference and header values

The outer lexer recognizes reference names; the inner argument type is command-specific. The following forms are supported by the corpus and the native handlers already traced:

| Form | Typed shape / evidence |
|---|---|
| `$pos(x y)` | Two integer coordinates. Used by movement, blue-wing, visual, set-position, and other position-taking directives. |
| `$region(x y width height)` | Four integer values. Used by `#messagebox` geometry and the `#when moved` region form. |
| `$time(n)` | Integer-like time operand. The corpus uses values such as 100, 150, 300, 350, 500, 600, 800, 1,000, and 1,500 in different directives. Do not assume one universal time unit or convert it to milliseconds without the consuming method's evidence. |
| `$weapon(n)` | Integer weapon-slot operand; in `#attack` the command reads it after attacker and opponent. |
| `$hit(n)` | Integer damage argument passed to the selector's `damage:` parameter. It is not a Boolean hit flag. The 10 `#attack` instances use -1, 0, 1, 10, 3,800, or 7,500. |
| `$attr(name=value)` | Attribute name plus a raw value string. Its type is determined by the attribute, not by the reference token itself. |
| `$unit(name)`, `$pilot(name)`, `$item(name)`, `$flag(name)` | Named references. Wildcard Unit nouns are special only in the relevant native event matcher; they are not rewritten as ordinary names. |

Corpus validation found 1,538 `$pos`, 35 `$region`, 73 `$time`, 10 `$weapon`, and 10 `$hit` references in active directives. All **1,666** instances have the expected arity and base-10 integer tokens. All 2,066 `$attr` references contain a nonempty attribute name followed by `=`; the value remains raw and may contain spaces or additional equals signs. The reusable typed decoder in `tools/reference_values.py` emits coordinate-pair, rectangle, or scalar-integer values for the five primitive forms, splits `$attr` only at the first equals sign, and preserves named/unknown references without coercion.

Header values are plain payload strings, not `$...` references. Across the 53 stage headers, `#stage:` carries a human-readable title, `#mapimage:` and `#mapfield:` carry the Stage/map identifier, and `#bgm:` carries a two-digit symbolic ID (the seven observed values are 02, 05, 06, 07, 08, 09, and 10). `#win:` and `#lose:` are natural-language condition descriptions. They are preserved as strings; the text alone is not a complete executable win/lose predicate specification.

Other observed raw payload forms include `#playsound NAME` and `#prompt PILOT-NAME`, while `#visual` takes an asset-name atom followed by two `$pos(...)` references and one `$time(...)` reference. The six distinct `#playsound` names and all direct NIB image resource names are inventoried in [ASSET_REFERENCE_INDEX.md](ASSET_REFERENCE_INDEX.md). Missing media bytes are not guessed from symbolic names.

## Dialogue and selection-option line formats

Dialogue is not itself a # directive. A complete scan of all 57 decoded scenario files found **5,155 non-directive text lines**:

| Line kind | Count | Observed shape |
|---|---:|---|
| Speaker/dialogue line | 5,135 | `<speaker-expression>[, <display-name>][ @ <anchor>]:<body>` |
| Selection option | 20 | `- <opaque-choice-id>:<body>` |
| Unclassified | 0 | All corpus lines contain the top-level separator |

The first prefix token is retained as an opaque speaker/portrait expression rather than normalized into a guessed character/pose schema. Every observed speaker expression contains a hyphen-separated suffix; 64 distinct expressions use a trailing space-plus-`?` marker, occurring on 161 dialogue lines. The optional comma field occurs on 449 lines and is preserved as the display-name string. An `@` anchor occurs on 2,247 lines: 2,132 textual names, 88 `$pos(x y)` references, and 27 `$side(...)` references.

The reference scan found 89 `$pos` and 29 `$side` references anywhere in speaker prefixes. One `$pos` and two `$side` references occur without an `@` anchor, so they remain in the raw prefix and are not forced into the anchor slot. Four dialogue bodies contain literal dollar signs, but none matches the `$name(...)` reference form; three of those four bodies also contain percent characters. Their interpolation/format semantics have not been established and are not substituted by the parser.

All 5,135 speaker bodies begin with one literal space after the colon in the recovered corpus. The 20 choice-option lines are distributed across prompt-bearing sections and use opaque keys (for example, `s5_mountains`); the key is not treated as display text. A trailing `?` in a speaker expression and whitespace around the prefix are preserved exactly.

The tested lossless prefix helper is `tools/dialogue_format.py`. It returns the original line, raw prefix, raw body, line kind, optional raw speaker expression/display name/anchor or choice identifier, and reference-name hints. It deliberately does not resolve a portrait, speaker identity, anchor target, or body interpolation. The existing `TextLine` AST continues to retain the original line verbatim.

`#endchat` is an active directive. Its relationship to dialogue grouping and message-box behavior is a runtime question, separate from the text-line grammar.

## Parser scope and limitations

tools/scenario_parser.py provides a structural AST containing sections, generic directive nodes, dialogue/text nodes, and commented-out lines. Directive payloads are lexed without assigning command-specific semantics. It checks section boundaries and conditional nesting while preserving unknown directives.

tools/parse_scenarios.py reports counts and structural diagnostics without printing dialogue or command payloads. Its --strict mode fails on structural diagnostics. Event target cross-reference observations are reported separately because the runtime semantics of missing event sections are not yet known. The separate dialogue helper classifies speaker and choice prefixes losslessly; it does not replace the original TextLine representation or resolve body interpolation.

Remaining parser work is limited to directive/runtime semantics that cannot yet be established from the corpus and binary, not the structural representation of dialogue prefixes or the NIB resource-name mapping.
