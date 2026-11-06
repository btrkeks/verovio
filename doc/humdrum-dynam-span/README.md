# Worded Humdrum dynamic spans

An ended crescendo or diminuendo with `!LO:HP:word` imports as a `dynam`
with `tstamp2`. `!LO:HP:dash` also sets `extender="true"`, which draws dashes.
Both use italic text, the RDF word or the usual `cresc.` / `decresc.` default,
and `t` with `%s` substitution. An explicit RDF font style overrides italic.
The usual hairpin endpoint, staff, placement, color, and vertical group rules
apply. A span's location ID has an `S1` suffix.

When a token also supplies a level, such as `p<`, the level's text is moved
into the span before the word. The word begins with U+2060 WORD JOINER and U+00A0 NO-BREAK SPACE.
The joiner keeps SVG consumers from collapsing the leading space at the
font change. The gap stays inside the word's text node so MEI export and
reimport preserve the level as a separate music-glyph run. The renderer is unchanged.
The span retains its timing, placement, color, and vertical group. A level's
`DY:color` remains on its own `rend`, so it can differ from the span's color.

Enclosed levels keep their brackets or parentheses around the level alone.
The enclosure uses delimiter text around a nested `rend`, so the level remains
a music glyph after MEI export and reimport. Editorial levels keep an inline
`supplied` wrapper around their content. Custom `DY:t` text, curly and angle
delimiters, `DY:rj` / `cj`, and level color remain in the level's text subtree.
The combined element uses the span's vertical group, including when `DY:vg`
differs. Justification applies to the combined text flow.

The elements stay separate when an explicit `DY` placement disagrees with
the span's resolved staff or side. An unset side is treated as below.
Without an explicit `DY` placement, the span's `HP` placement governs the
combined element.

Long labels can occupy all available room before a short span ends. The
renderer then has no room for a dash. The short custom and braced repros
check the complete label gap; their `-long` variants also require dashes.

A start without an end retains the existing `dir` fallback. `t` alone keeps
a wedge when there is an end. Disabled `word=false` and `dash=0` use the
existing layout-parameter convention and keep a wedge.

Build and run the fixtures from the repository root:

```sh
mkdir -p build
cd build
cmake ../cmake
make -j8 verovio
cd ..
python3 doc/humdrum-dynam-span/verify.py \
  --binary "$PWD/build/verovio" --output /tmp/verovio-dynam-span --png
```

The script renders every `.krn` fixture to MEI and SVG, verifies the attributes
in `expected.json`, checks unique MEI IDs, and checks dash rectangles in the
rendered span groups. It also checks continuation in both systems, dynamics
alignment, staff-relative positions, and timemap export. `--png` requires
`rsvg-convert` and Pillow. It checks every fixture with a simultaneous level and worded span for zero
intersecting ink pixels and at least three pixels of separation at 2x scale,
both on the Humdrum render and after an MEI roundtrip. Isolated level masks
include custom text, delimiters and editorial content. The three independent
verifier repros are retained as `verifier-level-*.krn`. Pass `--base-binary` to compare the unchanged control fixtures
with a baseline build.

For a 200-page regression and performance comparison, populate
`OUTPUT/corpus/` with 200 terminated Humdrum files, build the base checkout,
and run:

```sh
python3 doc/humdrum-dynam-span/compare.py \
  --base /tmp/verovio-dynam-base --output OUTPUT --round 2
```

The two CLI builds must have the same generated `git_commit.h` version stamp.
Verovio includes that build stamp in the SVG description. Equalizing this
untracked build input allows byte comparison without removing musical output
or metadata. The comparison uses `--xml-id-seed 1` on both sides and requires
exact SVG equality.

The native benchmark runner links the same optimized objects as each CLI.
It preloads the 200 texts and resources, then times `LoadData` and
`RenderToSVG(1)` separately with a monotonic clock. It checks SVG content and
per-page output sizes outside the timed region.

Three sweeps render all 200 pages with both versions. Within each sweep,
each page is rendered on both sides before the next page. The first side
alternates by page and sweep. On a host with different core classes, pin the
comparison to one CPU with `taskset -c CPU` so both versions use the same core.
For a busy host, `chrt -b 0` applies the same batch scheduling policy to both
workers and avoids interactive sleeper credit while they wait on commands.

`perf.json` includes all runs, per-page wall and CPU timings, load, output
bytes, medians, and ranges. The check fails when either the head median or
the aggregate time exceeds the corresponding base time by more than two
percent. CPU time separates executed work from time spent waiting for the
scheduler. These measurements cover page 1 of each input, matching the CLI
regression.
