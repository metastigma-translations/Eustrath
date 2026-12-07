# Scenario format — first structural specification

This document records only syntax observed in the 57 decoded scenario files from the supplied archive. It is not a complete specification of runtime behavior. The parser intentionally preserves unknown commands and all dialogue text instead of guessing at their meaning.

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

## Dialogue lines

Dialogue is not itself a # directive. Lines may begin with a speaker/emotion identifier and can contain additional display metadata such as position or side references before the dialogue separator. For example, $side(...) occurs in dialogue lines in addition to command-level references. These lines are preserved verbatim as TextLine nodes; their speaker syntax, interpolation references, and rendering behavior are not yet parsed.

#endchat appears as an active directive. Its exact runtime relationship to dialogue grouping and message-box behavior still needs to be established from the original executable.

## Parser scope and limitations

tools/scenario_parser.py provides a structural AST containing sections, generic directive nodes, dialogue/text nodes, and commented-out lines. Directive payloads are lexed without assigning command-specific semantics. It checks section boundaries and conditional nesting while preserving unknown directives.

tools/parse_scenarios.py reports counts and structural diagnostics without printing dialogue or command payloads. Its --strict mode fails on structural diagnostics. Event target cross-reference observations are reported separately because the runtime semantics of missing event sections are not yet known.

This is the foundation for the next steps: formalize directive-specific arguments, parse dialogue metadata/interpolation, and implement a deterministic interpreter against recorded behavior from the reference executable.
