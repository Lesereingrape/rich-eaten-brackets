# `pip install praisonai[ui]` prints `pip install praisonai`

![CI](https://github.com/Lesereingrape/rich-eaten-brackets/actions/workflows/ci.yml/badge.svg)
[Release v0.2.3](https://github.com/Lesereingrape/rich-eaten-brackets/releases/tag/v0.2.3) -- tagged trees are exactly what the install command below builds from.

Rich is the nicest way to make a Python CLI look good, and it has one silent failure mode:
**brackets the author meant as text are markup**. `[ui]`, `[y]`, `[name]`, `pkg[extra]` are deleted
before the reader sees them; an unmatched `[/ui]` raises `MarkupError` and prints nothing at all.
Rich does not warn. The tests usually do not catch it either, because they assert on the string
that was passed to `print`, not on what came out of the terminal.

`rich-eaten-brackets` reads a source tree, works out **which `print` is actually Rich's**, and
reports the brackets a user will lose -- with the line it printed and the line the user sees.

```bash
pipx install git+https://github.com/Lesereingrape/rich-eaten-brackets.git
# ...or without git, from the wheel on the latest Release:
pipx install https://github.com/Lesereingrape/rich-eaten-brackets/releases/download/v0.2.3/rich_eaten_brackets-0.2.3-py3-none-any.whl
rich-eaten-brackets src/                     # or: python -m rich_eaten_brackets [path ...]
```

Not on PyPI yet -- `pip install rich-eaten-brackets` 404s. The two paths above are the supported ones, and
both were run against what is published here: each installs a CLI that exits 1 on `tests/fixtures/bristles.py`
with the findings shown below. A clone needs no install step at all:
`python -m pytest` runs against `src/` (see "Tests").

## What a finding looks like

```
$ rich-eaten-brackets tests/fixtures/bristles.py
tests/fixtures/bristles.py:29: print deletes [crewai]
    printed: 'install the [crewai] package first'
    shown : 'install the  package first'
tests/fixtures/bristles.py:30: print deletes [y]
    printed: 'continue? [y]/[n]'
    shown : 'continue? /'
tests/fixtures/bristles.py:36: print ->stderr deletes [ui]
tests/fixtures/bristles.py:50: print deletes [c]
    printed: '[c] Continue anyway'
    shown : 'Continue anyway'
tests/fixtures/bristles.py:63: print raises on an unmatched closing tag: closing tag '[/ui]' at position 5 doesn't match any open tag
tests/fixtures/bristles.py:78: print deletes [bold]
    printed: 'see [bold] for bold text'
    shown : 'see  for bold text'
scanned 1 files -> 16 findings (lost=14 crash=2 wrapped=1, 1 more not selected by --state) in 1 files
```

Six of those sixteen findings are shown and the rest have the same shape; every line above is
verbatim, summary included -- re-run against a clean venv holding `pip install
git+https://github.com/Lesereingrape/rich-eaten-brackets.git` (Rich 15.0.0), where every line above and
the summary came back the same, with exit code 1. That check was repeated for 0.2.3 against the pushed
commit `40b425f6865d` in a fresh venv (it resolved `rich 15.0.0`): same 16 findings, same summary line,
same exit code. The `[c]` and `[bold]` rows are the two ends of one rule: both names are
real Rich styles, and both are still findings because a space stands on each side of them -- they are
the word the reader came for, not a colour. The fixture marks its own expected verdicts in trailing comments, so
`tests/test_scan.py` grades the scanner against the file instead of against a table someone has to
keep in sync.

Exit code is `1` when anything was reported, so it fits a CI gate. `--json` gives the same findings
with the rendered `before`/`after` strings, `--state lost,crash,wrapped` picks the verdicts, and
`--explain` prints the rule table instead of scanning.

## The rule

Rich's parser is one regex, `rich.markup.RE_TAGS`:

```python
((\\*)\[([a-z#/@][^[]*?)])
```

A bracket pair is a tag **only when its first character is `a-z`, `#`, `/` or `@`**. That single
fact decides everything a CLI can safely print:

| you wrote | Rich does | verdict |
| --- | --- | --- |
| `[ui]`, `[y]`, `[name]`, `pkg[extra]`, `[args...]` | consumed, text gone | **lost** |
| `press [c] to continue`, `choose [s]/[d]` | a real style, but applied to a menu letter: the letter is gone | **lost** |
| `[nosuchstyle]` mid-text | consumed silently (an unknown style is not an error) | **lost** |
| `[/ui]` alone | `MarkupError` -- nothing in that call reaches the screen | **crash** |
| `print(" [I]")` then `print(" [/I]")` | the opener is safe (uppercase is not a tag), but `/` is, so the closer raises: a marker written as a pair crashes on its second half | **crash** |
| `[X]`, `[4]`, `[I]`, `[Errno 2]`, `['a', 'b']`, `[*]`, `[--flag]`, `[Y]/[N]?` | not a tag, printed as written | kept |
| `[bold]saved[/bold]`, `[dim]x[/]` | intentional styling | styled |
| `[observe]found it[/observe]`, `[theme]x[/theme]` | a name Rich cannot parse, but the literal closes its own run -- so it was markup (a project theme, most likely) | styled |
| `[bold red]Failed to evict pod: boom` | the tag **opens** the message with its text glued to it, so the style simply runs to the end of the line; every word survives | styled |
| `Using svc app from [bright_blue]svc:app` | the same glued shape in the middle of a message: the colour is on the value, and the value reaches the screen | styled |
| `[bold red] Invalid argument passed` | a space follows the tag, but every word of the name is longer than one character and Rich parses it as a style -- a full style spec heads a message, it is not a key to press | styled |
| `[blue]\n==== rule ====` | the tag opens a block on its own line: the line under it is blue, and nothing is deleted | styled |
| `  [c] Continue anyway` | the same name, but a space or a tab away from its text: that is the key the menu is asking for, and it is gone | **lost** |
| `[brand]welcome`, when the same file writes `[brand]…[/brand]` anywhere | the file's own style vocabulary | styled |
| `\[ui]` (an odd number of backslashes) | escaped, printed as `[ui]` | escaped |
| a >80-column literal through `rich.print` | re-folded when piped or redirected | wrapped |

`grammar.py` keeps that regex as a constant and `tests/test_grammar.py` asserts it is still
`rich.markup.RE_TAGS.pattern`, so if Rich ever changes the grammar the suite fails instead of the
README quietly going stale. Every verdict is then checked against a live `Console`, because the
regex alone cannot tell `\[ui]` (survives) from `[ui]` (does not).

### Why a consumed tag is not always a finding

The `styled` rows above all have their brackets eaten by Rich, and none of them loses a word the
reader needed. That distinction is not decoration -- it was measured. Nine fresh default-branch trees
(pdm, prefect, autogen, OpenHands, aider, textual, poetry, modelscope, NeMo) produced **34 `lost`
tags under a rule that only asked "was the token consumed?"**, and all 34 were the author's own
markup: `[primary]STATUS:[/] {text}` in pdm, `[bold red]Failed to evict pod: {e}` in prefect,
`[observe]> Found mentioned issues: {x}[/observe]` in autogen's `_gitty.py`, `[b]The app returned:`
in textual. `benchmarks/intent_demotions.py` reconstructs the three rules over one population and
writes every demoted tag with the evidence that silenced it to
`benchmarks/intent_demotions_2026-12-09b.json`; across all eighteen trees it demotes 1,511 of the 1,578
consumed tags -- 1,421 close their own run, 79 open the run they style, 9 are names the file pairs
elsewhere, 2 are full style specs heading a message -- and leaves 67 findings. The reconstruction is
checked against the shipped scanner rather than trusted: `unexplained` counts the tags the two disagree
on and is 0 in every row, and `now_tags` equals the CLI's own count everywhere. No demotion eats a word
written outside its brackets. 0.2.3 re-ran the whole audit
(`benchmarks/intent_demotions_2026-12-09c.json`) and every row's counts reproduce, with the fourth
evidence kind demoting **0** tags in these eighteen trees -- the link rule's effect lives entirely in the
ansible-lint tree, which is why it was measured across the full table instead (see below). On the noisy
trees the ratio is the whole
point: mcp-agent goes 430 consumed tags down to 25 findings, PraisonAI's legacy CLI 393 down to 21, and
apache/airflow -- 8,066 files, 149 consumed tags, mostly its own CLI's status lines
(`rich.print("[green]All ok. Providers Manager was not initialized during the CLI parsing.")`) --
down to none.

A CI gate that starts by telling a maintainer to escape their styling gets its next report ignored,
so the verdict asks a second question -- did the author mean markup? -- and accepts four pieces of
evidence: this literal closes the run, the same file pairs this name elsewhere, the tag opens the message
-- its text glued to it, or the block on the next line -- under a name Rich parses as a style, or the tag
is a `[link=target]` opener. With that rule the
34 are silent, and the real ones still fire: 21 lost hints in `cli/legacy/` at PraisonAI
`be03b2cef01c` (the base of #7185) and 0 on `main` today.

The third piece of evidence is deliberately narrow, and whitespace is what makes it so. PraisonAI's own
legacy menu writes `print("  [c] Continue anyway")` and `print("  [i] Ignore and add to .gitignore")`
-- a leading tag, a name Rich parses as a style, and two letters the reader never saw. A style run
continues from its tag: the text is glued to it (`[bold red]Failed to evict`) or the tag heads a block
below it (`[blue]` alone on a line, then the rule it colours). Requiring that -- no space and no tab
between the tag and its text -- keeps both of those silent while the two menu letters stay findings.
All three shapes are pinned in `tests/fixtures/bristles.py`, one line each.

The block shape came from a live false positive, not from a table. Sweeping apache/airflow `main`
(`d1214a5624ab`) reported one `lost` tag, and it was this: `airflow-e2e-tests/tests/airflow_e2e_tests/conftest.py:1255`
prints `console.print(f"[blue]\n{'=' * 50}")`, a tag on its own line above the rule it colours, in a
file with no `[/blue]` anywhere. Widening the rule for one line is only safe if that line is rare, so
it was counted first: that shape accounted for exactly one reported finding in all 26 trees, and
re-running the whole sweep after the change leaves every other row identical to the
run before it (`brackets_sweep_2026-12-09c.json` vs `brackets_sweep_2026-12-09d.json`). The airflow
tree is in `benchmarks/intent_demotions_2026-12-09.json` too, where that same tag is listed as demoted
with no word missing outside its brackets.

The same thing happened again one tree later, in litestar `05cb007069b6`, and it moved the rule twice.
Six tags were reported, all in `litestar/cli/_utils.py`, and none of them is a key:

```python
console.print(f"[bold red] Invalid argument passed --app {app_path!r}: Expected 'module_path:app'")   # :340
console.print(f"Using {app_name} app from [bright_blue]{app_string}")                                  # :404
```

`[bright_blue]` sits mid-message with its value glued to it, which is plainly a colour, but the
leading-tag evidence only looked at the start of a message, so the shape was unrecognised. `[bold red]`
is heading a message with a space after it -- the exact whitespace that says "key" for `[c] Continue
anyway`. The difference between the two is the name itself: `[bold red]` is a *full style spec* (every
word of it longer than one character, and Rich's `Style.parse` accepts it), and nothing in a CLI menu
asks you to press "bold red". So a glued style tag is styling anywhere in the message, and a style spec
at the head of one is styling even when a space follows it -- while `[c] Continue anyway` (one
character, set off) and `see [bold] for bold text` (a style name used as the word itself) stay findings.
Both litestar shapes and both boundaries are pinned in `tests/fixtures/bristles.py`. The order here was
the reverse of the good one -- `grammar.classify` changed first and the fixture lines were pinned after
-- so the claim rests on the counted before/after instead: `benchmarks/sweep_real.py` runs over all 36
trees with the 0.2.1 build and then with this one, and
`benchmarks/ab_0.2.1_vs_0.2.2_2026-12-09.json` holds that diff -- 187 findings down to 181 with 35 of 36
rows byte-identical, the six that moved being exactly the six litestar lines above. PraisonAI's legacy
CLI still reports its 21 hints and mcp-agent still 25 plus the one `MarkupError`, so this release moved
the six tags and nobody else's evidence.

A fourth false positive arrived with a tree nobody had swept before: ansible/ansible-lint
`9df622993b27`, 187 files, three `lost` tags, all of them inside one
`if __name__ == "__main__":` demo in `src/ansiblelint/output.py`:

```python
console.print("foo [error]dimmed[/] [link=https://google.com]google.com[/link]")    # :435
console.print("foo [error]dimmed[/] [link=https://google.com]name[casing][/link]")  # :436
```

Those are correctly-written links. Rich turns `[link=target]text[/link]` into a hyperlink span and keeps
every word -- rendering line 435 gives the plain text `foo dimmed google.com` carrying
`Span(11, 21, 'link https://google.com')` (measured on rich 14.3.4). But `Style.parse` *raises* on
`link=https://google.com`: the `=` is handled by the markup renderer, not by the style parser. So a
verdict that asks only "does this name parse as a style?" calls a working feature a deleted word. 0.2.3
adds a fourth piece of evidence for it, `grammar.is_link_tag` -- the only one of the four that reads the
name's shape instead of the code around it. It was counted before shipping:
`benchmarks/link_rule_blast_radius_2026-12-09.json` re-scans 47 of the 50 trees that were in the table then,
with 0.2.2 and again with
0.2.3, and 24 of the files it locates contain `[link=`, yet the rule moves **zero** findings anywhere
except the tree that inspired it, where ansible-lint goes from 3 lost tags to 1.

The one that survives is genuine, and it is still not worth a PR. `[casing]` on line 436 is an
ansible-lint *rule tag* -- `name[casing]`, defined at `src/ansiblelint/rules/name.py:40` -- printed inside
a link label, and the render really does eat it: `foo dimmed name`, with `casing` gone and only a
zero-width `Span(15, 15, 'casing')` left where the tag was. A developer block that no user of that tool
runs is not something to send a maintainer at 21:00 UTC. The line does mark the remaining limit, though:
`[repr.number]` and `[repr.path]` two lines above are Rich *theme* keys (`"repr.number" in
rich.theme.DEFAULT_STYLES` is True while `Style.parse("repr.number")` raises), and `[error]` on these two
lines is not even that -- Rich's `get_style` answers an unknown name with a null style rather than
raising. What keeps all of those silent is the closer the author wrote, not any judgement of the name: a
tag that only works because some theme, Rich's or the program's, happens to carry it is invisible to a
static scan.

## Which `print` this follows

A missing bracket only matters if the sink runs Rich's parser, so the scanner resolves the binding
rather than grepping for `print(`:

```python
from rich import print                 # print(...)
from rich import print as pretty       # pretty(...)
import rich                            # rich.print(...)
import rich.console                    # rich.console.print(...)
c = Console(); c.print(...)            # any name bound to a Console instance
Console().print(...)                   # a freshly built one
from rich import Console as C          # C().print(...)
from rich import get_console           # get_console().print(...) / g = get_console(); g.print(...)
```

A `from rich import print` inside a function shadows the builtin for that function; a name that
gets rebound stops being a sink for that function. `file=sys.stderr` is flagged, because that is
the copy a pipe or a test harness reads, not the one a human watches.

## What it declines to report

- the builtin `print` and `logging.*` -- no markup parser runs, nothing is lost;
- a tag the author meant as markup: this literal closes its run, the same file pairs that name
  elsewhere, or the tag opens what it styles under a name Rich parses as a style -- glued to its text
  anywhere in the message, or heading the message even with a space between them when the name is a full
  style spec (see the styled rows of the table -- `[bold red]Failed to evict pod` and
  `[bold red] Invalid argument passed` lose no words, while `  [c] Continue anyway` loses the letter);
- a `[link=target]` opener, closed by `[/link]` or not: Rich turns it into a hyperlink span whose text
  reaches the screen (`render("a [link=x]site[/link]")` has the plain text `a site`, measured on rich
  14.3.4), and the name is not something `Style.parse` accepts, because the `=` is handled by the markup
  renderer. ansible-lint's console demo wrote exactly that, and 0.2.2 called two of its tags deleted
  words (see the table);
- a token whose span touches an f-string hole: `f"[{colour}]"` is not a static literal, and
  masking holes with anything that cannot be a style name invents a `MarkupError` the shipped code
  cannot raise (see `binding.HOLE_FILLER`);
- a `print` in a file that does not parse, and files under `build/`, `dist/`, `venv/`, `node_modules/`,
  `.git/`, `site-packages/` and friends;
- names rebound mid-function -- it misses the call rather than telling you to escape a name it
  cannot prove is Rich's.

False alarms cost review trust; misses cost nothing. Every one of those choices is pinned by a test.

## Validated against

`python -m rich_eaten_brackets` over the trees checked out on the machine this was written on
(`benchmarks/brackets_sweep_2026-12-09f.json` holds what `benchmarks/sweep_real.py` measured across these
36 trees and 47,798 files -- 72 `lost`, 1 `crash`, 114 `wrapped`; every row carries the counts, the sink
breakdown and a `provenance`
field saying whether it is a git clone and at which commit, because a row from a stale clone is not a
claim about today's upstream. The `@ \`sha\`` rows are fresh default-branch tarballs pulled and pinned
for a run). `benchmarks/brackets_sweep14_2026-12-09.json` adds eight more well-known-team trees --
11,353 files, and every one of them zero in all three states -- and `benchmarks/brackets_sweep16_2026-12-09.json`
adds six more (1,424 files, one finding), and `benchmarks/dagster_longpath_2026-12-09.json` adds the one
tree a tarball could not deliver here (6,132 files, one `wrapped` hint), so the table totals 51 trees and
66,707 files with the same 72 `lost`, the same 1 `crash` and 115 `wrapped`. Those fifteen rows are the ones
written with a pinned `owner/repo` + `sha` and a
`snapshot_check`, which `benchmarks/verify_snapshot.py` re-counts against the live git-tree API (it did
not pass on the older 36: `sweep_real.py` records a display label and an `upstream_tip` short sha there,
so those rows are checkable by eye but not machine-re-countable as published. That is a gap in the
artifact, not a claim that they were verified):

| tree | files scanned | lost | crash | wrapped |
| --- | --- | --- | --- | --- |
| mcp-agent (lastmile-ai) @ `f62d84935081` (upstream tip, re-pulled) | 596 | 25 | 1 | 4 |
| airflow (apache) @ `d1214a5624ab` (tip, 47.9k stars) | 8066 | 0 | 0 | 6 |
| litellm (BerriAI) @ `2943139cd71a` (tip, 64.8k stars) | 10165 | 0 | 0 | 0 |
| localstack @ `8b9a79f05846` (tip, 65.1k stars) | 884 | 0 | 0 | 3 |
| snakemake @ `459b40235b50` (tip) | 233 | 0 | 0 | 0 |
| deepeval (confident-ai) | 2132 | 1 | 0 | 23 |
| crewai (clone @ `21f25b5ba`, 2026-10-25) | 1451 | 2 | 0 | 17 |
| crewai devtools cli.py @ `f754383446` (blob read back from upstream) | 1 | 2 | 0 | 2 |
| PraisonAI legacy CLI file | 7 | 21 | 0 | 19 |
| PraisonAI `cli/legacy` @ `be03b2cef01c` (the base of #7185) | 14 | 21 | 0 | 14 |
| PraisonAI @ `f11a4e58c4a0` (all four merged) | 5732 | 0 | 0 | 20 |
| autogen (microsoft) @ `8390985108cb` | 546 | 0 | 0 | 0 |
| aider (Aider-AI) @ `5dc9490bb35f` | 147 | 0 | 0 | 0 |
| textual (textualize) @ `5e5b7ef58b8c` | 987 | 0 | 0 | 0 |
| poetry (python-poetry) @ `3e3f1827b91d` | 452 | 0 | 0 | 0 |
| prefect (PrefectHQ) @ `a43c2c9be574` | 1962 | 0 | 0 | 2 |
| pdm (pdm-project) @ `28a968968606` | 243 | 0 | 0 | 0 |
| modelscope @ `d5e038e15ac9` | 3378 | 0 | 0 | 0 |
| NeMo (NVIDIA) @ `013866a26c11` | 1717 | 0 | 0 | 0 |
| OpenHands (All-Hands-AI) @ `866c20e34726` | 18 | 0 | 0 | 0 |
| astrbot | 886 | 0 | 0 | 0 |
| opentelemetry-python | 870 | 0 | 0 | 0 |
| locust | 156 | 0 | 0 | 0 |
| kombu (celery) | 195 | 0 | 0 | 0 |
| botocore 1.44.20 | 292 | 0 | 0 | 0 |
| aiohttp | 173 | 0 | 0 | 0 |
| litestar @ `05cb007069b6` (tip) | 1148 | 0 | 0 | 0 |
| gradio (gradio-app) @ `76932b2daecc` | 786 | 0 | 0 | 4 |
| hatch (pypa) @ `893fa13ccd61` | 398 | 0 | 0 | 0 |
| huggingface_hub @ `0966dc7101d1` | 275 | 0 | 0 | 0 |
| dbt-core (dbt-labs) @ `0121bc0fbafe` | 61 | 0 | 0 | 0 |
| ragflow (infiniflow) @ `e978d9a75751` | 167 | 0 | 0 | 0 |
| Model-Optimizer (NVIDIA) @ `5b7b3bce7e49` | 1694 | 0 | 0 | 0 |
| sqlfluff @ `6e1f56ea0fd2` | 518 | 0 | 0 | 0 |
| fastapi-cli (fastapi) @ `c0577020f161` | 66 | 0 | 0 | 0 |
| agent-framework (microsoft) @ `24295d06ce83` | 1382 | 0 | 0 | 0 |
| mlflow @ `703256f56dca` (master) | 2956 | 0 | 0 | 0 |
| SQLMesh @ `ed7ea65967bd` | 515 | 0 | 0 | 0 |
| chroma (chroma-core) @ `de23e66316ca` | 251 | 0 | 0 | 0 |
| evidently (evidentlyai) @ `34771fe41c08` | 805 | 0 | 0 | 0 |
| conan (conan-io) @ `08068793dd07` (develop2) | 1096 | 0 | 0 | 0 |
| langchain (langchain-ai) @ `7df1c4928078` | 2681 | 0 | 0 | 0 |
| spack (LLNL) @ `a8157c26d920` (develop, cloned) | 1188 | 0 | 0 | 0 |
| ansible @ `439ded179564` (devel, cloned) | 1861 | 0 | 0 | 0 |
| ansible-lint (ansible) @ `9df622993b27` | 187 | 1 | 0 | 0 |
| httpie (httpie/cli) @ `5b604c37c6c6` | 133 | 0 | 0 | 0 |
| cookiecutter @ `c88fbe921c97` | 90 | 0 | 0 | 0 |
| molecule (ansible) @ `846339b52140` | 161 | 0 | 0 | 0 |
| nornir (nornir-automation) @ `fabbd15abed0` | 49 | 0 | 0 | 0 |
| pipenv (pypa) @ `a97b5b48cdd2` | 804 | 0 | 0 | 0 |
| dagster (dagster-io) @ `1d4848bf6f4e` (cloned) | 6132 | 0 | 0 | 1 |

The All-Hands-AI row is kept as measured rather than dropped, but it is a weak negative: that
repo's default branch is TypeScript now (18 `.py` files left in the tarball), so it says nothing
about Rich usage. The same caveat applies to ragflow (167 `.py` files on a mostly-Go branch), and
microsoft/agent-framework reports 0.2k stars against 896 forks today, so that row is about its 1,382
files rather than a badge. fastapi-cli is only 66 files and is swept because it is the canonical
`[extra]` install-hint CLI -- `pip install 'fastapi[standard]'` -- printing through Rich; its escaping
is correct, so it reports nothing. gradio's four findings are all `wrapped`: those messages are escaped
and simply run past 80 columns, which is exactly what the third check exists to say.

spack and ansible were not measurable from a tarball at all, and the first run recorded them as errors
instead of zeros: `codeload` serves both archives fine, but `tarfile.extractall` on Windows refuses the
paths past `MAX_PATH` in spack's test fixtures and ansible's integration targets, so the tree arrives
half-written. `benchmarks/sweep_longpath.py` re-measures them from a depth-1 clone given
`core.longpaths=true`, which reaches every tracked file at the same sha -- 1,188 and 1,861 `.py` files,
both zero. Their rows also carry `skipped_paths`: the walker does not descend into any directory named
`dist`, `build` or `site-packages`, which in ansible's case skips two tracked integration-fixture files
whose collection happens to be called `python/dist`, and those two are scanned on their own (also clean)
so a zero row means "no finding" rather than "not looked at". conan's 1,116 tracked `.py` files against
1,096 scanned are the same directory rule, and `verify_snapshot.py` reconciles the two numbers instead of
letting them sit unexplained.

The six trees in `benchmarks/brackets_sweep16_2026-12-09.json` (1,424 files) were scanned with 0.2.3 and
each row pins the default-branch tip it measured (`measured_at_tip: true`, with `default_branch_tip` next
to it), so these are current upstream rather than a local snapshot. Five are zeros. ansible-lint's single
finding is the one described above, and it is the only non-zero row added since the last release. Two more
repos are recorded as errors and not as clean: `huggingface/cli` returns 404 because the HF CLI ships in
`huggingface/huggingface_hub`, which is already in the table. dagster's tarball hit the same
`WinError 206` spack did, and it has since been re-measured the way spack was: a depth-1 clone given
`core.longpaths=true`, sparse-checkout disabled, at `1d4848bf6f4e` on `master`. That run scanned 6,132
`.py` files with 0 lost tags, 0 crashes and one `wrapped` hint -- `dagster_dbt/cli/app.py:271` prints
"Your Dagster project has been initialized. To view your dbt ..." through `console.print`, which has no
`soft_wrap`, so a piped copy of that setup message re-folds at 80 columns. Nothing is deleted, so nothing
is filed upstream. `verify_snapshot.py` reconciles that row too: 6,356 tracked `.py` blobs in the live
tree, 6,132 after the walker's own directory skips, `truncated=False`.

The mcp-agent row is the one tree re-measured from upstream instead of trusted from a local snapshot
(`benchmarks/mcp_agent_f62d84935081_scan.json` holds the run), and it shows both failure modes in a
user-facing path. The REPL help that `mcp agent chat` prints is
`/tools [server], /resources [server], /prompt <name> [args-json], /history [clear]`, and every
argument placeholder in it is deleted before the user reads it: `/tools , /resources , /prompt <name> , /history `.
The same repo's streaming demo marks each iteration with a pair: `examples/basic/streaming_demo/main.py`
prints `" [I]"` when an iteration starts (line 152) and `" [/I]"` when it ends (line 154). Uppercase is
the reason that looks safe, and uppercase is only half the rule -- the first-character class is
lowercase-only, so `[I]` prints as written, but `/` is in that class whatever follows it, so the closer
is a real closing tag with nothing open. Both lines were reproduced against an installed Rich: the
first prints ` [I]`, the second raises
`MarkupError: closing tag '[/I]' at position 1 doesn't match any open tag`, so the demo dies halfway
through the stream it was demonstrating. The 25 `lost` tags in that tree are four names, every one of
them a placeholder or a prefix -- 12 × `[server]`, 8 × `[client]`, 3 × `[args-json]`, 2 × `[clear]`,
across 8 files -- and ` Server does not support logging/setLevel` is typical: the bracketed word that
told the reader which side of the connection spoke is simply not there. Both were reproduced against an
installed Rich and reported in
[lastmile-ai/mcp-agent#856](https://github.com/lastmile-ai/mcp-agent/issues/856).

The zeros are the point of the negative rows: a project that does not print through Rich reports
nothing, so the report can be added to CI without a wall of noise. The PraisonAI row is the defect
behind [MervinPraison/PraisonAI#7185](https://github.com/MervinPraison/PraisonAI/pull/7185) and
#7187 -- 21 install hints whose package names and menu letters never reached a terminal.

The pinned crewAI row is the honest version of that clone row: `work/repos/crewai` is six weeks old,
so the one file was re-fetched from upstream `main` by blob sha and scanned again. It reports the same
two findings, in `lib/devtools/src/crewai_devtools/cli.py:1833` and `:1900`, where
`console.print` displays `Updated crewai dep in pyproject.toml` for a line that meant
`crewai[tools]`. Reported as [crewAIInc/crewAI#10351](https://github.com/crewAIInc/crewAI/issues/10351)
with a 2-line escape plus a guard test that renders all 172 bracketed literals in that file
(PR [#10352](https://github.com/crewAIInc/crewAI/pull/10352)). A maintainer closed both on 2026-12-08
with "Not used for the genernal public" -- the devtools CLI is internal tooling, so the lost brackets
never reach a customer's terminal. The finding stands as a measurement, not as an accepted defect.

## Is the guard test watching? (`--blind`)

```bash
python -m rich_eaten_brackets --blind src
```

A bracket fix usually lands with a test that lists the literals it protects:
`assert "praisonai\\[api]" in hint`. That shape holds only until somebody prints a new one. The
flag answers, without running anything, **how** each escaped bracket in a markup sink is watched --
`guarded` (a test asserts on a copy of that exact message), `named` (a test writes the bracket name
but asserts on nothing that wide), or unwatched -- which is the difference between a *rule-shaped*
guard (render the string, require the bracket to survive) and a *name-shaped* one that only covers
the day it was written.

Measured on PraisonAI `main` at `f11a4e58c4a0`, a fresh tarball taken after
[#7185](https://github.com/MervinPraison/PraisonAI/pull/7185), #7187, #7196 and #7197 all merged
(each PR's reviewed file blobs are byte-identical to what `main` carries today, and the re-scan
still reports 0 lost / 0 crash; `benchmarks/brackets_sweep_2026-12-09.json` carries the tarball's
sha256 and a verdict row per site):

```
src: 56 escaped sites in the markup sinks, 2812 test files, 897 literals they assert on, names they name: 259 names
  52 guarded by an assertion on the message (50 of them by a test that also names this file), 0 named without one
  4 unwatched sites, 2 names: crewai,autogen, train
  unwatched praisonai-code/praisonai_code/cli/legacy/praison_ai.py:708: print escapes [train] ...
```

The four are the two `praisonai[train]` hints and the two `praisonai-frameworks[crewai,autogen]`
hints in the two `cli/legacy/` modules -- escapes that predate those PRs, correct today, and named by
no test. Two more (`direct_prompt.py:1357` and `:1358`) are `guarded` in the loose sense only: the
identical text is asserted for `praison_ai.py`, so the audit counts it but says 50-in-place-out-of-52
rather than crediting a guard with a file it never names. One merged hint is not among the 56 sites at
all: it lives in `def _run_aiui_dashboard(port, host, console)`, where `console` arrives as a
parameter, and the scanner declines to claim a sink it cannot prove is Rich's (see
"What this does not claim").

The first version of this flag reported **11** unwatched sites on this tree and was wrong about six
of them. PraisonAI's merged guard builds its table with
`f'pip install "praisonai-frameworks[{extra}]"' for extra in ("crewai", "autogen", ...)`, so the
bracket name appears inside brackets in neither string, and a scan of bracket-shaped constants alone
could not see the assertion. Expanding an f-string against the tuple the same file iterates fixes
that -- and only against a tuple the file actually lists: an f-string whose table arrives as a
parameter stays unwatched, because guessing a hole is how an audit starts calling blind spots
covered. The f-string's own fragments are excluded too, since `pip install 'proj[` is a substring of
every install hint in any project.

`--blind` reads a whole repo, so its comparison is deliberately coarse: an assertion counts for a
site even when the guarding test lives elsewhere, which under-reports blind spots rather than
inventing them. It never edits a file, and it exits 1 when it finds one, so it can gate CI.

## Tests

```bash
python -m pytest                 # 121 passed, no install step needed
```

`pyproject.toml` sets `pythonpath = ["src"]` for pytest, so that command works on a fresh clone.

The suite is written against installed Rich, not against this package's own behaviour:
`tests/test_grammar.py` measures every verdict table against a live `Console` -- including the
intent rows, where it asserts that a `styled` literal still prints every word outside its
brackets -- and that `closers()` needs the opener in the same literal, so an orphan `[/ui]` stays a
crash instead of quietly becoming evidence that `ui` is a style,
`tests/fixtures/bristles.py` is a defect file that marks its own expected verdicts in comments so
the scanner is graded against the fixture instead of a hand-kept table, and
`tests/test_cli.py` covers `--json`, `--state`, `--explain`, `--max`, exit codes, and a Windows
stdout set to `gbk` -- and re-runs the scan behind the sample block above, so a quoted line that
drifts from the tool fails the suite: a README gone stale about markup is the same bug this tool
reports in someone else's CLI. `tests/test_blind.py` grades the audit on a name-shaped guard, a
rule-shaped guard, a guard that lists nothing, a guard whose table is built by an f-string over a
literal tuple (and one over a parameter), and a copy that only another file asserts on. Everything
passes on Python 3.12 with rich 14.3.4 and on Python 3.11 with
rich 15.0.0; the escape-shape test reads the interpreter's warning category rather than hard-coding
it, because 3.12 promoted `invalid escape sequence` from `DeprecationWarning` to `SyntaxWarning`
while Rich's rendering of `\[ui]` never changed.

## Prior art

Rich's own documentation says to escape with `rich.markup.escape` or `\[`, and `rich.markup.escape`
is exactly what the fix looks like -- what is missing is a way to find *where* it is needed. This is
that finder: the grammar is taken from Rich's `RE_TAGS`, the verdicts from a real `Console`, and the
binding analysis from the AST. If a tool like this already exists, open an issue with a link and I
will point the README at it.

## What this does not claim

It does not prove the program is correct, only that these literals will be damaged by the markup
parser. It does not follow a sink across a function or module boundary, so a wrapper like
`def emit(x): console.print(x)` hides its callers' brackets. It cannot judge an interpolated token.
It does not patch files. And it is not a security tool: a deleted bracket is a wrong message, and a
`MarkupError` in a confirmation prompt fails closed -- the human is never asked, which is a bug
worth fixing precisely because it is not a bypass.

The `wrapped` verdict has a limit worth stating, because the real-world case that found it is not
detectable this way. It fires on a **literal** longer than the console width; an *interpolated* message
can reflow at runtime while its literal stays short, and this tool cannot know the length of the hole.
That is not a hypothetical: in confident-ai/deepeval, `deepeval/test_run/test_run.py` imports
`from rich import print` and prints `f"Warning: failed to save test run to {db_path}: {e}"` to stderr, so
the console re-wraps the finished string. On the Actions runner the fold lands inside the words
`disk I/O error` -- the exact substring their own
`test_storage_failure_is_a_warning_not_an_error` asserts -- which is why that test fails in run
`47429988247` (a `push` on `main`) while passing on a laptop. Sweeping the render width over that
message splits the phrase at 20 of the 81 widths tried, and the same line silently drops a bracketed path
segment: `/run/[ci]/deepeval.db` reaches the terminal as `/run//deepeval.db`. The fix is to print
diagnostics through `Console(..., soft_wrap=True, markup=False)`; detecting that pattern statically would
mean guessing a path length, so this tool declines instead of guessing.

MIT licensed.
