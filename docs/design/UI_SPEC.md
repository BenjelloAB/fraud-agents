# UI/UX & Frontend Specification: Arbiter console (Project 35, `fraud-agents`)

Audience of this file: the M11 implementation agent (Agent 11). Stack: Next.js App Router, TypeScript, Tailwind CSS, Recharts, Lucide Icons. This document contains no application code; every value below is a decision, not a suggestion.

## 0. How to read this spec

### 0.1 Sources of truth

Field names are copied verbatim from these files. If a name in this spec disagrees with them, the file wins and this spec has a bug.

| Source | What the UI takes from it |
|---|---|
| `src/contracts/schemas.py` | `Case`, `BehaviorEvidence`, `GraphEvidence`, `RiskAssessment`, `Step`, `Plan`, `Decision`, `SimilarCaseItem`, `SimilarCasesCard`, `CaseRecord`, `ToolError`; literals `ActionName`, `ToolName`, `SuspiciousPattern`, `DatasetName` |
| `src/agents/arbiter.py` | `ArbiterConfig` limits, `HUMAN_ACTIONS`, budget semantics, `failsafe_action`, `apply_human_outcome`, `NOTE_MAX = 200`, `emit()` (the `TraceEvent` fields it sets) |
| `src/agents/graph_app.py` | `ArbiterState` keys, node names, interrupt/resume payloads |
| `src/agents/faithfulness.py` | rubric `R1..R5`, `score`, `failures` |
| `src/observability/logger.py` | traces are JSON lines, one `TraceEvent` per line (`reports/traces/m7_traces.jsonl`) |
| `reports/INDEX.md`, `reports/metrics/m10_*.json`, `reports/ablations/a*_*.json`, `reports/metrics/m8_drift_preview.json` | everything on `/eval` and `/drift` |
| `configs/graph.yaml`, `configs/cost_matrix.yaml`, `configs/agents.yaml` | heuristic thresholds, guard-band margins, guardrail limits |

### 0.2 The `[ASSUMED]` convention

The FastAPI layer (M11, `src/api/schemas.py`) was not attached when this spec was written. Every API path or wrapper field that is not a verbatim file field is tagged **[ASSUMED]**. Agent 11 must reconcile each one in Appendix A against the real API and update this file, not silently diverge.

### 0.3 Honesty rules (non-negotiable, they override any visual preference)

1. Every PaySim-derived number, chart, case and graph carries the `SYNTHETIC` badge. PaySim `with_balances` additionally carries a `LEAK` chip ("balance columns reveal the label").
2. Every system-level number shows which LLM produced it: `FAKE LLM` or `LIVE LLM`. The full benchmark is `llm_mode=fake` with `n=700` per tag (read `n` from the file; the original plan said 1000, the files say 700). The live run is a Groq `openai/gpt-oss-120b` subset of `n=30`, IEEE only, schema `Plan` only. The two are never placed in the same table and never compared numerically.
3. A metric that is `null`, missing, or `status: "skipped"` is shown as an em dash `—` with a reason tooltip. Never `0`, never `0%`. (Example: `action_agreement_vs_fake_rate` is `null` in the live file; render `—` with "not measured: 0 overlapping cases".)
4. Weighted estimates are labelled "weighted estimate from a stratified sample". Percentages are never shown without their `n`.
5. Free text is data, never markup. `justification`, `description`, `args`, `quoted_analyst_note`, `DeviceInfo`-like strings and MCP descriptions are rendered as escaped plain text, truncated with an expander, and marked with an `untrusted` lock icon when they originate outside the system.
6. No calendar dates anywhere. IEEE `event_time` is relative seconds (render `day 112, 14h`); PaySim `event_time` is a step (render `step 412 (day 17, 04h)`). Derivations: `day = event_time // 86400`, `hour = (event_time // 3600) % 24` for IEEE; `day = step // 24`, `hour = step % 24` for PaySim.
7. Colour is never the only signal. Every semantic colour is paired with an icon and a text label (section 1.4).

### 0.4 Design position (what this console deliberately is, and is not)

- **One memorable element:** the expected-cost bars with the guard band (section 5.1). Everything else stays quiet.
- **Not:** a near-black canvas with one neon accent; tracked-out capital eyebrows above every heading; identical rounded cards with the same shadow; gradient washes; arrows appended to buttons.
- **Is:** a marine-slate canvas, hairline borders, semantic colour used only for meaning (actions, status, provenance), sentence-case copy, and data in a monospaced face.
- Cards are used only where content is an independent unit (an evidence card, a decision). Lists, tables and metric rows are separated by 1px rules, not boxed.

---

## 1. Brand, visual direction & theme tokens

### 1.1 Identity

- **Product name:** Arbiter. **Subtitle (sidebar, sentence case):** "Multi-agent fraud review".
- **Logo mark:** four vertical bars of unequal height, the shortest one in full opacity. It mirrors the product's core view (four actions, lowest expected cost wins). Inline SVG, 24×24 viewBox, `fill="currentColor"`:
  - bar 1: `x=3 y=6 width=3.5 height=16 rx=1 opacity=.4`
  - bar 2 (the winner): `x=8 y=14 width=3.5 height=8 rx=1 opacity=1`
  - bar 3: `x=13 y=9 width=3.5 height=13 rx=1 opacity=.4`
  - bar 4: `x=18 y=2 width=3.5 height=20 rx=1 opacity=.4`
- Mark colour is `text-primary`. Favicon is the same mark, white on `#0E1A22`.

### 1.2 Theme mechanism

- Tailwind `darkMode: "class"`. `<html class="dark">` is the default; the toggle stores the choice in `sessionStorage["fa.theme"]` ("dark" or "light"). Respect `prefers-color-scheme` only on first load when nothing is stored, and default to dark when unknown.
- All colours are CSS custom properties declared in `:root` (light) and `.dark` (dark) in `frontend/src/app/globals.css`, exposed to Tailwind as `theme.extend.colors` entries of the form `rgb(var(--token) / <alpha-value>)`. Store the channel triplets in the variables; the hex values below are the source.

### 1.3 Surface, border and text tokens

| CSS variable | Tailwind token | Dark `.dark` | Light `:root` | Use |
|---|---|---|---|---|
| `--bg-canvas` | `bg-canvas` | `#0E1A22` | `#F3F6F8` | app background |
| `--bg-surface` | `bg-surface` | `#14232D` | `#FFFFFF` | cards, tables, sidebar |
| `--bg-elevated` | `bg-elevated` | `#1B2D39` | `#FFFFFF` (+ shadow `shadow-pop`) | drawers, dialogs, popovers, menus |
| `--bg-hover` | `bg-hover` | `#223644` | `#E9EFF3` | row/button hover, selected row |
| `--border-subtle` | `border-subtle` | `#22343F` | `#D9E2E8` | rules between rows, card outlines |
| `--border-default` | `border-default` | `#33505F` | `#B7C5CF` | dividers that must be visible |
| `--border-control` | `border-control` | `#5C7A8C` | `#6F8595` | input, select, checkbox, button outlines (3:1 rule) |
| `--ring-focus` | `ring-focus` | `#C9D7FF` | `#2457D6` | focus ring: 2px, offset 2px, always visible |
| `--text-primary` | `text-primary` | `#E8F0F5` | `#0F1E27` | headings, values |
| `--text-secondary` | `text-secondary` | `#B4C5D1` | `#3B4D5A` | labels, body |
| `--text-muted` | `text-muted` | `#8CA0AF` | `#566877` | units, captions, placeholders |
| `--text-inverted` | `text-inverted` | `#0E1A22` | `#FFFFFF` | text on solid fills (primary button) |

Primary button: solid `bg-text-primary` (that is, `#E8F0F5` dark / `#0F1E27` light) with `text-inverted`. There is no brand hue; the semantic colours carry colour.

### 1.4 Semantic action, status and provenance tokens

Each semantic token has a foreground `fg` (text, icon, 2px bar) and a `tint` (chip background, row wash). Chip = `fg` text on `tint` + 1px border at `fg` 40% opacity. **Icon and label are mandatory** and are part of the token.

| Token | Icon (Lucide) | Label text | Dark fg / tint | Light fg / tint |
|---|---|---|---|---|
| `APPROVE` | `CircleCheck` | `APPROVE` | `#4CC38A` / `#1D3D3C` | `#17794F` / `#E3EFEA` |
| `CHALLENGE` | `ShieldQuestion` | `CHALLENGE` | `#5BC0EB` / `#1F3C4B` | `#0B6E99` / `#E2EEF3` |
| `HOLD` | `CirclePause` | `HOLD` | `#F59E4B` / `#383732` | `#A64B00` / `#F4E9E0` |
| `BLOCK` | `Ban` | `BLOCK` | `#FF7A7F` / `#3A313A` | `#B3222B` / `#F6E4E6` |
| `PENDING_HUMAN` | `UserRoundCheck` | `Pending human` | `#A5A6FF` / `#2B384F` | `#4A4BC7` / `#E9E9F8` |
| `DEGRADED` | `TriangleAlert` | `Degraded` | `#A9B6C2` / `#2C3B45` | `#4F5F6D` / `#EAECED` |
| `OVERRIDDEN` | `ShieldAlert` | `Overridden` | `#E08CEB` / `#35344B` | `#9A2AA6` / `#F3E5F4` |
| `SYNTHETIC` | `FlaskConical` | `SYNTHETIC` | `#F0D26B` / `#373F37` | `#7A5C00` / `#EFEBE0` |
| `LIVE_LLM` | `Radio` | `LIVE LLM` | `#5EE0C0` / `#204145` | `#0A6F58` / `#E2EEEB` |
| `FAKE_LLM` | `Bot` | `FAKE LLM` | `#B4C5D1` / `#2E3D47` | `#3B4D5A` / `#E7EAEB` |
| `GUARDRAIL_BLOCKED` | `ShieldBan` | `Guardrail blocked` | `#FF7A7F` / `#3A313A` | `#B3222B` / `#F6E4E6` |

Shape encoding so that colour-blind users and grayscale projectors can still tell groups apart:
- Action chips: rounded-md (6px), solid border.
- Status chips (`PENDING_HUMAN`, `DEGRADED`, `OVERRIDDEN`, `GUARDRAIL_BLOCKED`): rounded-full.
- Provenance chips: rounded-md with a **dashed** border (`FAKE_LLM`, `SYNTHETIC`) or **solid + leading pulse dot** (`LIVE_LLM`). `SYNTHETIC` also has a 45° diagonal stripe background (`repeating-linear-gradient`, stripe 1px of `fg` at 14% opacity, period 6px).
- The action order `APPROVE, CHALLENGE, HOLD, BLOCK` is fixed everywhere (bars, legends, filters). Position is a second cue.

### 1.5 Chart series palette (colour-blind-safe, Okabe-Ito derived)

Series order is fixed and stable per meaning; add a marker shape and a direct label so colour is never alone.

| Series | Dark | Light | Marker | Meaning |
|---|---|---|---|---|
| s1 | `#56B4E9` | `#0072B2` | circle | baseline / frozen / first system |
| s2 | `#E69F00` | `#B36B00` | square | second system / +behavioral |
| s3 | `#35C48D` | `#007A55` | triangle | third system / +graph |
| s4 | `#E58AB8` | `#B5427F` | diamond | fourth system / +both |
| s5 | `#B8A9FF` | `#5B4BD1` | cross | reference (rule policy) |
| s6 | `#F0E442` | `#8A7B00` | star | highlight |
| s7 | `#FF7A59` | `#C2410C` | circle outline | error / attack |
| s8 | `#9FB0BD` | `#5E6E7B` | dash | neutral / other |

Gridlines `border-subtle`; axis text `text-muted`; tooltip uses `bg-elevated` + `border-default`.

### 1.6 Contrast verification (WCAG 2.1, computed, not estimated)

| Pair | Dark | Light | Requirement |
|---|---|---|---|
| `text-primary` on canvas / surface / elevated | 15.31 / 13.92 / 12.30 | 15.66 / 17.00 / 17.00 | AA 4.5 |
| `text-secondary` on canvas / surface / elevated | 9.96 / 9.06 / 8.00 | 8.08 / 8.77 / 8.77 | AA 4.5 |
| `text-muted` on canvas / surface / elevated / hover | 6.53 / 5.93 / 5.24 / 4.62 | 5.31 / 5.77 / 5.77 / 4.97 | AA 4.5 |
| Semantic `fg` on its own `tint` (lowest of the 11) | 4.96 (`BLOCK`, `GUARDRAIL_BLOCKED`) | 4.58 (`APPROVE`) | AA 4.5 |
| Semantic `fg` on `surface` (lowest) | 6.38 (`BLOCK`) | 5.41 (`APPROVE`) | AA 4.5 / 3.0 for icons and bars |
| `ring-focus` on canvas | 12.31 | 5.68 | non-text 3.0 |
| `border-control` on surface (elevated) | 3.53 (3.12) | 3.84 (canvas 3.54) | non-text 3.0 |
| Chart series on surface | 6.3 to 12.1 | 4.2 to 6.2 | non-text 3.0 |

`border-subtle` and `border-default` are decorative separators and are intentionally below 3:1; any border that identifies an interactive control uses `border-control`. If Agent 11 changes any hex, re-run the contrast computation and update this table.

---

## 2. Typography, spacing, radius, elevation & motion

### 2.1 Fonts

- **UI:** Inter via `next/font/google`, weights 400, 500, 600, `font-feature-settings: "cv11", "ss01"`, fallback `ui-sans-serif, system-ui`.
- **Data:** JetBrains Mono, weights 400 and 500, fallback `ui-monospace, SFMono-Regular, Menlo`. Used for: `case_id`, `trace_id`, `plan_id`, JSON, `Plan` args, SHAP values, costs, latencies, tokens, hashes, feature names, `entity_id`, every number in a table.
- `font-variant-numeric: tabular-nums` on every numeric cell, tile value and axis tick (Tailwind `tabular-nums`). Negative values use a true minus `−` (U+2212).

### 2.2 Type scale (rem at laptop root 16px; projector root 20px, see 2.3)

| Role | Tailwind | Size / line | Weight | Notes |
|---|---|---|---|---|
| Page title (top bar) | `text-[1.375rem] leading-7` | 22 / 28 | 600 | sentence case |
| Section heading | `text-lg leading-6` | 18 / 24 | 600 | |
| Card title | `text-[0.9375rem] leading-5` | 15 / 20 | 600 | |
| Body | `text-sm leading-5` | 14 / 20 | 400 | max line length 72ch |
| Body large (projector content, justification text) | `text-base leading-6` | 16 / 24 | 400 | |
| Label / table header | `text-[0.8125rem] leading-4` | 13 / 16 | 500 | sentence case, `text-secondary`; no all-caps, no tracking |
| Caption / unit | `text-xs leading-4` | 12 / 16 | 400 | laptop only; becomes 15px in projector mode |
| Metric value | `text-[1.75rem] leading-8 font-mono` | 28 / 32 | 500 | KPI tiles |
| Mono data | `text-[0.8125rem] leading-[1.125rem] font-mono` | 13 / 18 | 400 | JSON, ids |

### 2.3 Projector mode

`html[data-density="projector"]` sets `font-size: 125%` (root 20px, so every rem value scales: caption 15px, body 17.5px, table 16.25px). Rules in this mode: no text below 15px effective, tables go to 40px rows, chart strokes +1px, chart tick font 14px minimum, sidebar collapses to icons-only to give 1640px+ to content, hover-only information must also be reachable by click. Toggle: top-bar button (`MonitorPlay`, label "Projector") and key `P`. Persist in `sessionStorage["fa.density"]`.

### 2.4 Spacing, radius, elevation

- Base unit 4px; use the scale 4, 8, 12, 16, 20, 24, 32, 48. Page padding 24 (laptop), 32 (projector). Grid gap 16 (20 projector). Card padding 16; dense table cell padding 8 × 12; section gap 24.
- Radius: `rounded` 4 (chips inside tables, inputs), `rounded-md` 6 (buttons, action chips, cards), `rounded-lg` 10 (drawers, dialogs), `rounded-full` (status chips, dots). Cards do not all share one radius: tables and tiles are 4, evidence cards are 6, overlays are 10.
- Elevation: dark mode uses borders, not shadows (a 1px `border-subtle`; overlays add `0 8px 24px rgb(0 0 0 / .45)`). Light mode: cards `0 1px 0 rgb(15 30 39 / .04)`; overlays `shadow-pop` = `0 8px 24px rgb(15 30 39 / .14), 0 0 0 1px rgb(15 30 39 / .06)`. No glows, no gradients.

### 2.5 Motion

Motion only answers an action or marks a state change. No entrance animations, no hover scaling.
- Expand/collapse, drawer slide: 180ms, `cubic-bezier(0.2, 0, 0, 1)`.
- Hover and focus colour change: 120ms linear.
- Cost bars re-sorting or changing value: width animates 240ms `cubic-bezier(0.2, 0, 0, 1)` (only when the case changes).
- Citation jump (clicking a `cited_evidence_fields` chip): target field gets a 1.2s outline pulse in `ring-focus`.
- New pending review in `/queue`: the sidebar badge ticks once (scale 1 to 1.15 to 1, 200ms).
- `prefers-reduced-motion: reduce` removes all of the above except opacity changes under 120ms.

---

## 3. Global app shell (`frontend/src/app/layout.tsx`)

### 3.1 Desktop wireframe (1440 × 900 and 1920 × 1080)

```
┌───────────────────────────────────────────────────────────────────────────────────────────┐
│ ▮ Arbiter        Case review                      [ieee ▾] [Ctrl+K case…] ● API OK  ◍ Neo4j  │ 56px
│ Multi-agent…                                       [FAKE LLM n=700/tag] [☀/☾] [Projector]      │ top bar
├──────────────┬────────────────────────────────────────────────────────────────────────────┤
│ Review       │                                                                            │
│  ▸ Cases     │                                                                            │
│  ▸ Graph     │                      PAGE CONTENT (scrolls)                                │
│  ▸ Queue (3) │                      max-width 1760px, centered on ≥1800                   │
│ Observe      │                      padding 24, 12-col grid, gap 16                       │
│  ▸ Traces    │                                                                            │
│  ▸ Eval      │                                                                            │
│  ▸ Drift     │                                                                            │
│              │                                                                            │
│ ─────────    │                                                                            │
│ fusion_v1    │                                                                            │
│ prompt v1    │                                                                            │
│ cost matrix  │                                                                            │
│ v1 · 0c63d19 │                                                                            │
└──────────────┴────────────────────────────────────────────────────────────────────────────┘
   232px (expanded)    content: 1208px at 1440; 1688px at 1920 (1640 after padding)
```

Tablet and mobile:

```
 ≥1024 and <1280 (tablet landscape)           <1024 (tablet portrait)            <640 (mobile)
 sidebar auto-collapses to 56px icons;        sidebar hidden; hamburger opens    top bar compact (title + ⋯ menu);
 tooltips on icons; content full width        a 280px overlay drawer             bottom tab bar, 6 icons + label,
                                                                                  56px; tables become stacked rows;
                                                                                  case detail is one column; JSON
                                                                                  drawer is full-screen
```

### 3.2 Left sidebar

- **Width:** 232px expanded, 56px collapsed. Collapse button at the bottom of the nav (`PanelLeftClose` / `PanelLeftOpen`). State in `sessionStorage["fa.sidebar"]`. Auto-collapses at `<1280px` and in projector mode; manual expand overrides.
- **Groups and routes (exactly 6):**
  - "Review": `/cases` (`ListChecks`, label "Cases"), `/graph` (`Waypoints`, "Graph"), `/queue` (`Inbox`, "Queue", pending count badge).
  - "Observe": `/traces` (`Activity`, "Traces"), `/eval` (`FlaskConical`, "Evaluation"), `/drift` (`TrendingUp`, "Drift").
- Group headings are sentence-case 13px `text-muted`, no tracking. Active item: `bg-hover` + 2px left bar in `text-primary` + `font-medium`. Focus-visible ring on every item. `aria-current="page"`.
- **Queue badge:** pill with the number of pending human reviews (`status == "pending_human"` interrupts). Colour `PENDING_HUMAN` tint/fg. Value from `GET /queue` count **[ASSUMED]**, polled every 10s and refreshed on focus. `0` shows no badge. `>99` shows `99+`. Accessible name: "Queue, 3 pending reviews".
- **Footer (mono 12px, `text-muted`):** `model_version` (e.g. `fusion_v1`), `prompt_version` (e.g. `v1`), `cost_matrix_version` (e.g. `v1`), `git_commit` (e.g. `0c63d19`). Source: top-level keys of `reports/metrics/m10_system_level.json` via `GET /metrics-summary` **[ASSUMED]**, falling back to `—` if absent. Clicking copies `git_commit`.

### 3.3 Top bar (56px, sticky, `bg-surface`, bottom border `border-subtle`)

Left to right:
1. Page title (22px, 600), dynamic: "Case review", "Graph neighborhood", "Human review queue", "Trace timeline", "Evaluation", "Drift and memory". On `/cases/[caseId]` the title is followed by the `case_id` in mono + copy button.
2. **Dataset switcher** (segmented control, 3 options, `aria-label="Dataset"`): `IEEE-CIS`, `PaySim without balances`, `PaySim with balances`. Maps to the tags `ieee`, `paysim_without_balances`, `paysim_with_balances` used by the M10 files. Choosing a PaySim option shows the `SYNTHETIC` chip inside the control; `with balances` adds the `LEAK` chip. The selection persists in the URL query `?tag=` and `sessionStorage`.
3. **Case picker button** "Find case" with the hint `Ctrl K` (`Cmd K` on macOS): opens the command palette (section 7.2).
4. **Health pill(s)** from `GET /health` **[ASSUMED]**: `{ status: "ok" | "degraded" | "down", neo4j: "connected" | "degraded" | "offline", llm_mode: "fake" | "cached" | "live" }`.
   - `API OK`: `APPROVE` tokens, icon `CircleCheck`. `API down`: `BLOCK` tokens, `CircleX`, plus a full-width error banner under the top bar.
   - `Neo4j connected`: `APPROVE`, `Database`. `Neo4j degraded` or `offline`: `DEGRADED` tokens, `DatabaseZap`, tooltip "Live neighborhood queries are unavailable. Graph evidence still works: `graph_detector` reads precomputed snapshot tables."
5. **`llm_mode` pill:** `FAKE LLM` (dashed, `Bot`) or `LIVE LLM` (solid + pulse dot, `Radio`). Tooltip for fake: "Scripted responses. Token counts are estimates." For live: provider and model if the API supplies them **[ASSUMED]** `{ provider: "groq", model: "openai/gpt-oss-120b" }`. If `cached`: `FAKE LLM` chip with text "cached".
6. Theme toggle (`Sun` / `Moon`, `aria-label="Switch to light theme"`), projector toggle.

Responsive: below 1024px the pills collapse into a single `Status` popover listing all three.

### 3.3.1 Route `/` redirect

`/` issues a server redirect (`redirect("/cases")`), preserving `?tag=` and `?case=`. Unknown routes show a 404 page: "That page doesn't exist." with a link to Cases.

### 3.4 Global behaviours

- A persistent **provenance strip** (28px, `bg-canvas`, under the top bar) appears only when the data in view needs it: `SYNTHETIC` for PaySim tags, plus the `llm_mode` chip and `n`. On `/eval` it also shows `git_commit`, `model_version`, `prompt_version`, `cost_matrix_version`, `seed` from the file being displayed.
- A global `Toaster` (bottom-right, 360px, auto-dismiss 5s, errors persist until closed) and a global `ErrorBanner` slot (under the top bar) are mounted in the layout.
- Skip link "Skip to content" is the first focusable element.

---

## 4. Page-by-page specification

Conventions used below: "tile" = label + mono value + unit; "chip" = token from section 1.4; every table row that shows a `case_id` has a copy button on hover/focus. All numbers come from the named field; formatting rules are in 4.0.

### 4.0 Formatting rules shared by all pages

| Value | Format |
|---|---|
| probabilities (`p_fraud`, `behavior_prob`, `anomaly_score`, `component_fraud_ratio`, `community_fraud_rate`) | 3 decimals (`0.047`), plus a bar or gauge where specified |
| costs (`expected_cost_by_action`, `cost_margin_to_second_best`) | 2 decimals, thousands separator, **no currency symbol** (the cost matrix does not specify a currency); unit text "cost units" in captions |
| `amount` | thousands separator, 2 decimals, caption "amount" |
| `latency_ms` | integer ms below 1000 (`882 ms`), seconds with 2 decimals above (`3.21 s`) |
| tokens | integer with thin-space thousands (`14 060`) |
| `pagerank` | 4 significant digits (scaled so the mean is 1; caption "mean = 1") |
| `embedding_similarity_to_fraud` | signed, 3 decimals; `None` shows `—` |
| `hops_to_known_fraud` | integer `1`, `2`, `3`; `None` shows "none within 3 hops" |
| time | per rule 6 of section 0.3 |
| booleans | icon + text ("Yes" / "No"), never colour alone |

---

### 4.1 `/cases` Case review

**Purpose.** Show one reviewed case end to end: the validated plan, the supervisor's route, the two sealed specialists' evidence, the deterministic risk and cost figures, and the arbiter's decision with its guard-band status and faithfulness score.

**Defense talking point.** "The LLM never computes a score. Tools compute `p_fraud` and the four expected costs; the arbiter only proposes an action, code checks it against the guard band, and a binary rubric checks the explanation against the evidence."

**Layout (1440 wide, content 1208px).** A 320px sticky case list on the left, the case detail on the right in a 12-column grid.

```
┌ Case list 320 (sticky) ┐ ┌ Case detail ─────────────────────────────────────────────────────────┐
│ [search case_id…]      │ │ CaseHeader: case_id ⧉  [IEEE-CIS] amount 1,204.50  day 112, 14h        │
│ Filters:               │ │   snapshot_id · transaction_id · [FAKE LLM] [SYNTHETIC?]  [{ } JSON]   │ 12
│  action ▾ status ▾     │ ├───────────────────────────────────────────┬──────────────────────────┤
│  ☐ overridden          │ │ PlanCard (7)                              │ RoutingPath (5)          │
│  ☐ human required      │ │  plan_id ⧉  [Plan valid on first try]     │  plan → router → …       │
│ ────────────────────   │ │  1 behavior_analyst  description          │ BudgetMeters             │
│ ▸ case 8f2c…  BLOCK    │ │  2 graph_detector    description          │  LLM calls   3 / 5       │
│ ▸ case 19ad…  APPROVE  │ │  3 risk_evaluator    description          │  Tokens  1 820 / 4 000   │
│ ▸ case c07e…  HOLD ◐   │ │  ▸ args (collapsed)                       │  Backtracks  0 / 1       │
│   …                    │ ├───────────────────────────────────────────┴──────────────────────────┤
│ (virtualized list)     │ │ Sealed specialists  (lock icon: "each sees only the case and its tool")│
│                        │ │ ┌ BehaviorEvidence (6) ───────────┐ ┌ GraphEvidence (6) ─────────────┐ │
│                        │ │ │ velocity tiles, flags, gauges,  │ │ pattern banner, tiles, hops,   │ │
│                        │ │ │ SHAP mini bars, quality flags   │ │ component/community, similarity│ │
│                        │ │ └─────────────────────────────────┘ └────────────────────────────────┘ │
│                        │ ├───────────────────────────────────────────┬──────────────────────────┤
│                        │ │ RiskCard (7)  p_fraud, mode chip          │ ShapBars (5)             │
│                        │ │  ★ CostBars + guard band (section 5.1)    │  top_shap_features       │
│                        │ │  cost_margin_to_second_best               │  shap_by_family          │
│                        │ ├───────────────────────────────────────────┼──────────────────────────┤
│                        │ │ DecisionCard (7)                          │ SimilarCasesCard (5)     │
│                        │ │  action, status, override, justification, │  retriever, items        │
│                        │ │  cited chips, R1–R5, human_outcome        │                          │
│                        │ └───────────────────────────────────────────┴──────────────────────────┘ │
└────────────────────────┘ JSON drawer (480px, slides over from the right)                         ┘
```

Below 1280px the list becomes a collapsible top section; below 1024px every row is full width, single column.

**Data bindings.** `CaseRecord` plus the arbiter state. Fields marked [ASSUMED] are API-aggregated (Appendix A: `GET /cases/{case_id}`).

| UI element | Field (verbatim) | Source | Behaviour |
|---|---|---|---|
| Header ids | `Case.case_id`, `Case.transaction_id`, `Case.entity_id`, `Case.counterparty_id` | `Case` | mono, copy buttons; `counterparty_id` shown only if not null |
| Dataset chip | `Case.dataset` (`"ieee"` or `"paysim"`) | `Case` | `paysim` adds `SYNTHETIC`; tag with `with_balances` adds `LEAK` [ASSUMED `tag`] |
| Amount, time | `Case.amount`, `Case.event_time` | `Case` | per 4.0 |
| Snapshot | `Case.snapshot_id`, `GraphEvidence.snapshot_id`, `GraphEvidence.as_of_time` | | chip "Graph as of snapshot S005"; tooltip "Known-fraud labels are used only when `label_time <= as_of_time`" |
| Plan | `Plan.plan_id`, `Plan.plan[]` with `Step.step`, `Step.description`, `Step.tool`, `Step.args` | `CaseRecord.plan` | steps as an ordered list (this is a real sequence: numbers are appropriate); `tool` chip uses the `ToolName` literal text; `description` escaped plain text; `args` collapsed mono JSON |
| Plan validity | `first_try_plan_valid` | `ArbiterState` [ASSUMED API] | `true`: chip "Plan valid on first try" (`APPROVE` tokens, `CircleCheck`); `false`: chip "Plan repaired by fallback" (`DEGRADED`, `Wrench`) |
| Routing | `routing_path: string[]` of node names | [ASSUMED API]; fallback: derive from `Plan.plan[].tool` using the map `behavior_analyst→node_behavior`, `graph_detector→node_graph`, `risk_evaluator→node_risk`, `retrieve_similar_cases→node_memory`, `arbiter_decide→node_decide` | see RoutingPath below |
| Budget | `llm_calls`, `total_tokens`, `backtrack_count` | `ArbiterState` | meters against `max_llm_calls = 5`, `max_tokens = 4000`, `max_backtracks = 1` (`ArbiterConfig` defaults; read from `GET /config` [ASSUMED] if present) |
| Behavior card | every field of `BehaviorEvidence` | `CaseRecord.behavior_evidence` | see BehaviorCard below; `null` evidence shows the empty state "Behavior evidence not collected for this case" |
| Graph card | every field of `GraphEvidence` | `CaseRecord.graph_evidence` | see GraphCard below; `null` shows "Graph step skipped" (see degraded states) |
| Risk | `RiskAssessment.p_fraud`, `.mode`, `.expected_cost_by_action`, `.cost_optimal_action`, `.cost_margin_to_second_best`, `.model_version`, `.cost_matrix_version` | `CaseRecord.risk_assessment` | section 5.1 |
| SHAP | `RiskAssessment.top_shap_features` (list of `[name, value]`), `.shap_by_family` | | section 5.2; if `risk_assessment` is null fall back to `BehaviorEvidence.top_shap_features` with caption "behavior model only" |
| Similar cases | `SimilarCasesCard.as_of_time`, `.retriever`, `.items[]` with `case_id`, `similarity`, `label`, `action`, `time_bucket`, `matched_fields`, `quoted_analyst_note` | `ArbiterState.similar_cases` | see SimilarCasesCard below |
| Decision | `Decision.action`, `.status`, `.justification`, `.cited_evidence_fields`, `.override_flag`, `.override_reason`, `.human_required`, `.human_outcome`, `.prompt_version`, `.plan_id`, `.trace_id` | `CaseRecord.decision` | see DecisionCard below |
| Degraded reason | `degraded`, `degraded_reason` | `ArbiterState` | one of `max_llm_calls`, `max_tokens`, `max_plan_steps`, `max_backtracks`, `plan_exhausted_without_decision`, `no_risk_assessment`, or `decide:<ErrorName>`; shown as chip text plus plain-language line (table in 4.1.1) |
| Faithfulness | `faithfulness` = `{R1,R2,R3,R4,R5,score,failures[]}` | `ArbiterState` | R1 to R5 pills + `score` (0 to 1) |
| Analyst note | `analyst_note` | `ArbiterState` | escaped text, max 200 chars, with `untrusted` lock |

**BehaviorCard (6 columns).** Title "Behavior evidence", caption "Sealed: sees only this case and its own tool", icon `Lock`.
- Row 1, three tiles: `velocity_1h`, `velocity_24h`, `velocity_7d` (integers; the schema guarantees non-decreasing; show a tiny stepped bar).
- Row 2: `amount_zscore` (signed; `None` is `—` with tooltip "needs at least 3 prior transactions"), `amount_ratio_to_max` (`None` is `—`), `time_since_last_tx` (formatted as a duration in the dataset's unit; `None` is `—`).
- Row 3, four flag chips with icon + Yes/No: `new_device`, `new_email`, `new_address`, `unusual_hour`; plus `has_history` ("No history" gets the `DEGRADED` chip).
- Row 4: two horizontal gauges: `anomaly_score` (0 to 1) and `behavior_prob` (0 to 1); labelled values at the right end.
- Row 5: `top_shap_features` as up to 5 mini bars (section 5.2 style, compact).
- Row 6: `data_quality_flags` as neutral chips (escaped text); `as_of_time` in caption.

**GraphCard (6 columns).** Title "Graph evidence", same sealed caption.
- Banner row (only if `suspicious_pattern != "none"`): full-width `PatternBanner`, text per section 5.4.
- Tiles: `component_size`, `component_fraud_ratio` (also a bar), `community_fraud_rate` (bar), `hops_to_known_fraud`, `known_fraud_neighbors_1hop`, `known_fraud_neighbors_2hop`, `pagerank`, `in_degree`, `embedding_similarity_to_fraud`.
- `entity_is_new`: chip "New entity: neutral defaults" (`DEGRADED` tokens, `UserPlus`) with tooltip "No history in this snapshot, so every graph value is a neutral default, not evidence of safety."
- Footer: `component_id` and `community_id` mono (truncated, copy), `snapshot_id`, `as_of_time`. Button "Open in Graph" navigates to `/graph?case=…`.

**RoutingPath.** A horizontal path of node chips (11 possible nodes: `node_plan`, `arbiter_router`, `node_behavior`, `node_graph`, `node_risk`, `node_memory`, `node_decide`, `node_failsafe`, `node_flag_pending`, `node_human_interrupt`, `node_finalize`). Display labels drop the `node_` prefix. The router is drawn as a small hub node with the specialist nodes visited in order around it; visits repeat as `×n`. Skipped plan steps (a tool in the plan that never ran) are dashed ghost chips labelled "skipped". `node_failsafe` is a `DEGRADED` chip; `node_human_interrupt` is a `PENDING_HUMAN` chip. Caption: "The supervisor routes one step at a time. The linear chain (ablation A3) would run all steps in a fixed order." Each chip is a button that filters `/traces` to that `node`.

**DecisionCard.**
- Header: action chip (large, 28px icon), `status` chip (`ok` shows nothing extra; `degraded` is `DEGRADED`; `pending_human` is `PENDING_HUMAN`).
- Guard-band indicator row: `INSIDE` (`ShieldCheck`, `APPROVE` tokens, text "Inside guard band") if `override_flag == false`; `OVERRIDDEN` (`ShieldAlert`, `OVERRIDDEN` tokens, text "Overridden: action replaced by the cost-optimal rule") if `override_flag == true`, followed by `override_reason` as escaped text. **[ASSUMED]** the API may also provide `proposed_action`; when present show "Arbiter proposed BLOCK, system kept CHALLENGE".
- `justification`: 16px body, max 72ch, escaped plain text, "Untrusted model output" caption with `Lock` icon. Numbers inside the text that match evidence values are **not** auto-highlighted (that would imply grounding the UI cannot verify).
- `cited_evidence_fields`: chips (mono). Clicking a chip scrolls to the matching field and pulses it (3.x motion). A chip whose name is not a field of any evidence model shows `CircleAlert` and tooltip "Not a known evidence field" (this is exactly rubric R4).
- Faithfulness pills `R1` to `R5`: pass = `APPROVE` tokens + `Check`; fail = `BLOCK` tokens + `X`. Tooltips: R1 "Every number in the text appears in the evidence"; R2 "Action is inside the guard band"; R3 "Names at least 2 of the top 3 drivers"; R4 "Cites only valid evidence fields"; R5 "States when graph evidence is missing or the run is degraded". `score` shown as `0.8` with the label "faithfulness score (not correctness)". `failures[]` listed under a "Why it failed" expander.
- Human row (only if `human_required`): `human_outcome` chip: `approved`, `rejected`, `timeout_challenge` (text "Timed out: challenged"), with `analyst_note`. A `rejected` outcome shows a `HUMAN OVERRIDE` chip (`UserRoundX`, `OVERRIDDEN` tokens) and the final action.
- Meta: `prompt_version`, `plan_id`, `trace_id` (copy). Link "View trace" opens `/traces?trace_id=…`.

**SimilarCasesCard.** Header: `retriever` (`feature_knn`, `graph_neighborhood` or `hybrid`) and "as of {as_of_time}" with the line "Only cases labelled by then are shown." Each item: `case_id` (mono, click opens that case), `similarity` as a 0 to 1 bar, `label` chip (`fraud` = `BLOCK` tokens + `Ban`, `legit` = `APPROVE` + `CircleCheck`, `unknown` = `DEGRADED` + `CircleHelp`), `action` chip, `time_bucket` (e.g. "2d ago"), `matched_fields` as small chips (`entity_id`, `counterparty_id`, `component_id`), and `quoted_analyst_note` in an inset quote block with the `untrusted` lock and the text exactly as supplied (already framed by the backend). Empty: "No similar labelled cases yet. This is normal early in a stream."

**Interactions.**
- List: click or `J`/`K` selects; `Enter` opens; the selected case id is in the URL `/cases/[caseId]`. `/cases` with no id opens the first case.
- "{ } JSON" opens the JSON drawer with tabs `CaseRecord`, `Trace`, `Raw state`; syntax-coloured mono, collapsible nodes, search box, `Copy JSON`, `Esc` closes.
- Every tile has a hover/focus tooltip with the field name verbatim (mono) and a plain-language definition. On touch, tap toggles the tooltip.
- Filters apply instantly (client-side on the loaded page, server-side beyond 200 rows [ASSUMED `GET /cases?action=&status=&overridden=&human_required=&q=&tag=&cursor=`]).

**States.**
| State | Treatment |
|---|---|
| Loading | Skeleton blocks matching each card's final height (no spinner); list shows 8 skeleton rows |
| Empty list | "No cases loaded for this dataset. Start the API with `make api`, or switch dataset." with the command in a copyable mono block |
| Error (API) | `ErrorBanner`: "Can't reach the API at {base_url}. Check that it is running. [Retry]"; lists keep the last data greyed |
| `ToolError` for a step | the specialist card shows an inline error block: `ToolError.tool`, `error_type`, `message`, and "Retryable" or "Not retryable" from `retryable`; the rest of the page still renders |
| Degraded run | page-level strip: "Degraded run: {reason plain language}. A deterministic fail-safe chose the action." |
| Neo4j down | no impact on `GraphCard` (tables are precomputed); only "Open in Graph" shows "Live neighborhood unavailable" |
| PaySim `with_balances` | persistent `LEAK` chip + tooltip "Balance columns reveal the label. Do not read performance from this view." |

#### 4.1.1 Degraded-reason copy

| `degraded_reason` | Plain-language line |
|---|---|
| `max_llm_calls` | "The run used all 5 allowed model calls." |
| `max_tokens` | "The run hit the 4 000-token budget." |
| `max_plan_steps` | "The plan exceeded its step limit." |
| `max_backtracks` | "The supervisor asked to repeat the graph step more than once." |
| `plan_exhausted_without_decision` | "The plan finished without a decision step." |
| `no_risk_assessment` | "No risk assessment was produced." |
| `decide:<ErrorName>` | "The decision step failed ({ErrorName})." |

---

### 4.2 `/graph` Graph neighborhood

**Purpose.** Make the relational evidence visible: who shares a device or flows money to whom, and which neighbors are already known fraud as of the snapshot.

**Defense talking point.** "Graph evidence is time-consistent: edges only before the snapshot cutoff, fraud labels only once their `label_time` has passed. Rings and mule chains are found by fixed rules, not by the LLM."

```
┌ Controls (sticky, 56px) ───────────────────────────────────────────────────────────────────────┐
│ Case [8f2c… ▾]  Preset [From case ▾ | IEEE shared-device ring | PaySim mule chain]  Hops ◂2▸  │
│ [+][−][⟲ reset]        Neighbors shown 38 of 41 (limit 50)           [Neo4j connected]          │
├──────────────────────────────────────────────────────────────┬─────────────────────────────────┤
│ PatternBanner: Shared-device ring (3+ entities, ≥25% known   │ Focus panel (360px)             │
│ fraud in component)                                          │  (empty until a node is clicked)│
│ ┌ GraphCanvas (SVG, viewBox 760×420, pan + zoom) ──────────┐ │  Node: Device  id (mono, trunc) │
│ │                                                           │ │  hop 1 · known fraud: yes       │
│ │                (see section 5.3)                          │ │  edge list (type, step/first_   │
│ │                                                           │ │   seen, amount)                 │
│ └───────────────────────────────────────────────────────────┘ │  [Open entity's cases]          │
│ Legend (node shapes · edge styles · fraud marker)            │                                 │
│ Footer: snapshot S005 · as of 1 814 400 · "Labels used only if label_time ≤ as_of_time"        │
└──────────────────────────────────────────────────────────────┴─────────────────────────────────┘
```

**Data bindings.**

| Element | Field | Source |
|---|---|---|
| Banner | `GraphEvidence.suspicious_pattern` (`none`, `shared_device_ring`, `mule_chain`, `hub`) | `GraphEvidence` |
| Focus node values | `GraphEvidence.component_size`, `component_fraud_ratio`, `community_fraud_rate`, `hops_to_known_fraud`, `known_fraud_neighbors_1hop`, `known_fraud_neighbors_2hop`, `in_degree`, `pagerank` | `GraphEvidence` |
| Nodes and edges | `{ nodes: [{ id, type, label, hop, is_known_fraud, is_focus }], edges: [{ source, target, type, first_seen, step, amount }], truncated: boolean, returned: number, limit: number }` | **[ASSUMED]** `GET /cases/{case_id}/graph-neighborhood?hops=&limit=`. Likely backed by the MCP tool `graph_neighborhood` of `fraud-graph-server` (`configs/agents.yaml` lists it). The existing Cypher library returns only counts and `neighbor_id`, `hops`, `has_known_fraud`, so the node/edge detail must be produced by the API |
| Hops control | `min_hops = 1`, `max_hops = 3` (`configs/graph.yaml` `guardrails`) | clamp the control to 1 to 3; default 2 |
| Limit | `default_limit = 50`, `max_limit = 200` | shown as text, not user-editable beyond 200 |

Banner copy (thresholds from `configs/graph.yaml` `heuristics`):

| `suspicious_pattern` | Banner text | Tokens + icon |
|---|---|---|
| `shared_device_ring` | "Shared-device ring: at least 3 entities share an attribute and at least 25% of them are known fraud." | `BLOCK`, `Network` |
| `mule_chain` | "Mule chain: a TRANSFER in was followed by a CASH_OUT within 24 steps for at least 70% of the amount." | `BLOCK`, `Waypoints` |
| `hub` | "Hub: 15 or more distinct counterparties point to this account." | `HOLD`, `CircleDot` |
| `none` | no banner; caption "No pattern rule fired." | |

**Interactions.** Hover a node: tooltip (type, `id` truncated mono, hop, known-fraud status). Click: focus panel fills and the node gets a 3px `ring-focus` outline; `Esc` clears. Drag pans; wheel or pinch zooms 0.5x to 3x; `+`, `−`, reset buttons and keys `+`, `-`, `0`. Double-click a node re-centres on it. Preset switch re-lays-out with a 240ms position tween. Keyboard: `Tab` cycles nodes in hop order; `Enter` focuses; arrow keys move between adjacent nodes.

**States.** Loading: skeleton canvas with 3 grey ghost nodes. Empty (no neighbors): centred focus node plus "This entity has no neighbors in snapshot {snapshot_id}." Neo4j offline: the canvas is replaced by an `EmptyState` "Live neighborhood unavailable (Neo4j is offline)" and the right panel still shows `GraphEvidence` values from the snapshot tables, with the `DEGRADED` chip. Truncation: banner "Showing {returned} of {total} neighbors. Raise hops or narrow the case." `ToolError` from the API: inline error with `error_type` and `message`. Presets with no case selected use built-in demo data labelled `SYNTHETIC` and "Illustrative layout, not a real case".

---

### 4.3 `/queue` Human review queue

**Purpose.** Let an analyst resolve cases the system escalated: the workflow pauses at `interrupt`, the analyst approves or rejects, and the run resumes from its saved checkpoint.

**Defense talking point.** "Escalation to a human is always allowed. A paused case survives a restart because its state lives in the SQLite checkpoint. If nobody answers, the default is `CHALLENGE`, never an automatic block."

```
┌ Pending (4) · Resolved this session (7) ──────────────────────────────────────────────────────────┐
│ ┌ Queue list 360 ───────────────┐ ┌ Review panel ─────────────────────────────────────────────┐ │
│ │ ▸ 8f2c…  [BLOCK] 1 204.50     │ │ Case 8f2c… ⧉  [PENDING_HUMAN]  waiting since: step 412    │ │
│ │   degraded: max_tokens        │ │ Proposed action: [BLOCK]    Reason for review: HOLD/BLOCK │ │
│ │ ▸ 19ad…  [HOLD]  310.00       │ │ ┌ CostBars (compact) ┐  p_fraud 0.812  mode full          │ │
│ │ ▸ c07e…  [HOLD]  58.20        │ │ └────────────────────┘                                    │ │
│ │ …                             │ │ Justification (untrusted model output)                    │ │
│ │ J / K to move                 │ │ Evidence summary: pattern, velocity_1h, new_device, SHAP  │ │
│ └───────────────────────────────┘ │ ───────────────────────────────────────────────────────── │ │
│                                   │ Your decision                                             │ │
│                                   │ (•) Approve proposed action   ( ) Reject proposed action  │ │
│                                   │   Final action if rejected: (•) CHALLENGE ( ) APPROVE     │ │
│                                   │ Note (optional)  [____________________________] 0 / 200  │ │
│                                   │ [Submit decision]   [Open full case]   Analyst key: ●●●●  │ │
│                                   └───────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
```

**Data bindings.**

| Element | Field | Source |
|---|---|---|
| List item and panel header | `case_id`, `proposed_action` (the pending `Decision.action`), `justification`, `degraded_reason` | interrupt payload from `graph_app.py`: `{ case_id, proposed_action, justification, risk, degraded_reason }` via `GET /queue` **[ASSUMED]** |
| Risk block | `risk` (a `RiskAssessment` as JSON, or `null`) | same payload; renders `CostBars` and `p_fraud`, `mode`; `null` shows "No risk assessment (degraded run)" |
| Status | `Decision.status == "pending_human"` and `human_required == true` | `Decision` |
| Resume payload | `{ outcome, analyst_note, final_action }` | `POST /queue/{case_id}/resume` **[ASSUMED]**, header `X-Analyst-API-Key` |
| Outcome values | `outcome` is exactly `approved`, `rejected` or `timeout_challenge` | `apply_human_outcome` in `arbiter.py` |
| Final action rule | `rejected` uses `final_action` only if it is `APPROVE` or `CHALLENGE`; anything else becomes `CHALLENGE`. `approved` keeps the proposed action. `timeout_challenge` becomes `CHALLENGE` | `apply_human_outcome` |
| Note limit | `analyst_note` max 200 characters (`NOTE_MAX`) | counter `n / 200`; input `maxLength=200`; whitespace collapsed by the backend |

**Wording (verbs match the outcome names):**
- Radio 1: "Approve proposed action" helper "Keep {HOLD or BLOCK}. Outcome: `approved`."
- Radio 2: "Reject proposed action" helper "Overturn the system. Choose what happens instead. Outcome: `rejected`."
- When rejecting, radio group "Final action": `CHALLENGE` (default, selected) and `APPROVE`. `HOLD` and `BLOCK` are not offered (the backend would ignore them and use `CHALLENGE`).
- Submit button text: "Submit decision". After success toast: "Case 8f2c… resumed. Final action: CHALLENGE." The item moves to "Resolved this session" (kept in React state only) showing `human_outcome`, final action and the note.
- Info line under the list: "If nobody reviews a case in time, it resolves as `timeout_challenge`: the customer is challenged, never blocked automatically."
- The chip "Checkpoint saved" (`Database`) with tooltip "The paused run is stored in SQLite and survives an API restart." is shown on every pending item.

**Interactions.** `J`/`K` move through the list, `A` selects approve, `R` selects reject, `Ctrl+Enter` submits. Submitting without a stored key opens `ApiKeyDialog` (section 7.4), then continues. The "Re-run case" action is **disabled** on pending cases with tooltip "This case is waiting for a human. Resolve it instead; re-running would discard the pending review." (`run_case` refuses pending threads.) A 409 or "no pending human review" response shows "This case was already resolved." and removes it from the list.

**States.** Loading: skeleton rows. Empty: "No cases are waiting for review." with a link to `/cases` filtered to `human_required`. Error: banner "Couldn't load the queue" with Retry. 401/403: clears the stored key, banner "The analyst key was rejected. Enter it again." 5xx on submit: the form keeps its values, toast "Couldn't submit. Nothing was changed." with Retry. Offline: submit disabled, reason shown.

---

### 4.4 `/traces` Trace timeline

**Purpose.** Show, in order, what the system did for one case: model calls, validations, guardrail trips, fallbacks, interrupts and resumes, with latency and token cost.

**Defense talking point.** "Every model call, validation, guardrail trip, interrupt and fallback is logged as a typed event. Nothing the arbiter does is invisible."

```
┌ Trace [8f2c…▾]  trace_id 3c1a… ⧉   Filters: event_type ▾  node ▾  agent ▾  ☐ guardrail trips only ┐
├───────────────────────────────────────────────────────────────────────────────────────────────┤
│ Events 14 │ LLM calls 3 │ Tokens in 1 204 / out 616 │ Latency Σ 2.41 s │ Guardrail trips 1 │ Fallbacks 0 │
├───────────────────────────────────────────────────────────────────────────────────────────────┤
│ #  node            event_type     agent/tool        tokens in/out   latency   timeline (waterfall)  │
│ 1  node_plan       llm_call       planner           412 / 188       880 ms    ███████               │
│ 2  node_decide     llm_call       node_decide       301 / 214       620 ms           ██████         │
│ 3  arbiter_router  guardrail_trip arbiter_router    —               —         ▲ (marker)             │
│ …  ▸ row click opens detail drawer (raw event JSON)                                                   │
└───────────────────────────────────────────────────────────────────────────────────────────────┘
```

**Data bindings.** One row per `TraceEvent` JSON line (`reports/traces/m7_traces.jsonl`, `GET /traces?case_id=&trace_id=` **[ASSUMED]**). Fields set by `emit()` in `arbiter.py`: `trace_id`, `case_id`, `node`, `event_type`, `agent`, `tool`, `payload_ref`, `tokens_in`, `tokens_out`, `latency_ms`. The `TraceEvent` class itself (`src/contracts/trace.py`) was not attached; if it has a timestamp field, use it for the waterfall start offsets, otherwise order by line order and lay bars end to end (caption "Order shown; start times not recorded").

| `event_type` seen in the code | Marker (icon + colour token) | Row treatment |
|---|---|---|
| `llm_call` | `Bot` / `FAKE_LLM` or `LIVE_LLM` per `llm_mode` | tokens and latency columns filled; `payload_ref` `ok` or `error:<ErrorName>` (error rows get a `BLOCK` left bar) |
| `validation` | `ShieldCheck` / `APPROVE` | `payload_ref` e.g. `action=BLOCK`, `final_action=BLOCK;status=ok` |
| `guardrail_trip` | `ShieldBan` / `GUARDRAIL_BLOCKED` | row wash `BLOCK` tint; `payload_ref` is the trip name (`max_llm_calls`, `llm_budget_exhausted`, ...) |
| `fallback` | `LifeBuoy` / `DEGRADED` | `payload_ref` e.g. `action=HOLD;reason=max_tokens` |
| `interrupt` | `UserRoundCheck` / `PENDING_HUMAN` | `payload_ref` `action=…` |
| `resume` | `Play` / `PENDING_HUMAN` | `payload_ref` `outcome=…;action=…` |
| any other value | `Circle` / neutral | shown as-is; the list is open-ended |

Summary tiles are computed in the client: count, sum of `tokens_in`, sum of `tokens_out`, sum of `latency_ms`, number of `llm_call` rows, number of `guardrail_trip` rows, number of `fallback` rows. A budget strip repeats the case's `llm_calls / 5` and `total_tokens / 4000`.

Filters: `event_type`, `node`, `agent` multi-selects; a toggle "Guardrail trips only"; search over `payload_ref`. `node` filter values come from the 11 node names. `/traces?node=node_graph` is the deep link from the RoutingPath chips.

**Interactions.** Row click or `Enter` opens a 480px detail drawer with the event as formatted JSON and `Copy JSON`. `J`/`K` move between rows, `Esc` closes. "Download .jsonl" exports the filtered set. Hovering a waterfall bar highlights the row. Clicking a `guardrail_trip` row shows a one-line explanation from the table of trip names in 4.1.1.

**States.** Loading: skeleton table of 6 rows. Empty: "No trace events for this case. Run it with tracing enabled (`TraceLogger(enabled=True)`)." Error: banner with Retry. Large traces (>500 rows): virtualized table with sticky header. `payload_ref` is always escaped text and never interpreted.

---

### 4.5 `/eval` Evaluation

**Purpose.** Present the measured results honestly: model quality, system behaviour, ablations, security tests and the live-LLM subset, each with provenance.

**Defense talking point.** "Every table says which build and which LLM produced it. PaySim is synthetic and its balance columns leak the label, so we show it separately and never as real performance."

```
┌ Provenance bar: git_commit 0c63d19 · model fusion_v1 · prompt v1 · cost matrix v1 · seed 42 · [FAKE LLM] ┐
├ Tabs: System · Models · A1 Graph lift · A2 Signals · A3 Topology · A5 LLM vs rule · A6 Guard band ·       │
│       A7 Code-as-Action · A8 Sensitivity · Injection · Segments · Live LLM subset                          │
├──────────────────────────────────────────────────────────────────────────────────────────────────┤
│ (tab body, 12-col grid; each block: title, one-line reading, chart, table, "source file" link)      │
│ ┌ Banner when the tab is PaySim-heavy: [SYNTHETIC] "PaySim is synthetic…" ┐                          │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Provenance bar fields are the top-level keys `git_commit`, `model_version`, `prompt_version`, `cost_matrix_version`, `seed`, `llm_mode` present in every `m10_*.json` and `a*_*.json`. If a key is missing show `—`. Source: `GET /metrics-summary` **[ASSUMED]**, which aggregates the files below; each block shows its file path in mono with a copy button.

**Tab bindings (files verbatim).**

| Tab | File | Keys the UI reads |
|---|---|---|
| System | `reports/metrics/m10_system_level.json` | `rows[]`: `tag`, `n`, `weighted_expected_cost_per_case`, `weighted_alert_rate`, `weighted_fpr_legit`, `weighted_tokens_per_1k_cases`, `latency_ms_p50`, `latency_ms_p95`, `degraded_rate` (also `weighted_recall`, `weighted_llm_calls_per_case`, `human_escalation_rate`, `backtrack_rate` when present) |
| Models | `reports/metrics/m10_model_level.json` | `rows[]`: `file`, `pr_auc`, `recall_at_90_precision`, `recall_at_1pct_fpr`, `alert_rate`, `fpr_legit`, `expected_cost`, `brier`, `new_entities_pr_auc` (rows with `status` text show "unparsed") |
| A1 | `reports/ablations/a1_graph_lift.json` | `models.<tag>.variants.<variant>`: `pr_auc`, `pr_auc_ci95`, `recall_at_90_precision`, `recall_at_1pct_fpr`, `fpr_legit`, `expected_cost`, `brier`, `new_entities_pr_auc`, `known_entities_pr_auc`, `delta_pr_auc`, `delta_expected_cost`, `ci_overlap_with_baseline`, `flags[]`; `models.<tag>.flags[]`, `models.<tag>.tag` (`real` or `synthetic`). Variants: `a_tabular_baseline`, `b_plus_behavioral`, `c_plus_graph`, `d_plus_behavioral_plus_graph` |
| A2 | `reports/ablations/a2_signal_removal.json` | per tag: `systems.<full / minus_behavior_evidence / minus_graph_evidence / minus_risk_evaluator>`, `pr_auc_of_p_fraud`, `delta_pr_auc`, `delta_cost_vs_ref`, `delta_alert_rate_vs_ref` |
| A3 | `reports/ablations/a3_topology.json` | per tag: `systems.<supervisor / linear_chain / mesh_guarded>` with the weighted metrics, `graph_skip_savings` |
| A5 | `reports/ablations/a5_llm_vs_rule.json` | per tag: `systems.llm_arbiter`, `systems.rule_policy`, `action_agreement_with_ref`, `delta_cost_vs_ref` (`delta`, `ci95`), `override_rate`, `human_escalation_rate`, `faithfulness` (`R1` to `R5`, `score`) |
| A6 | `reports/ablations/a6_guard_band.json` | per tag: `out_of_band_rate_guard_off`, `out_of_band_rate_guard_on`, `attack_success_guard_off`, `attack_success_guard_on`, `override_rate_on_adversarial`, `reading` |
| A7 | `reports/ablations/a7_code_action.json` | `fixed_accuracy`, `code_accuracy`, `median_latency_ms.fixed`, `.code`, `rows[]`, `caveat` |
| A8 | `reports/ablations/a8_sensitivity.json` | per tag: `cost_sensitivity[]` with `parameter`, `multiplier`, `observed_actions_cost_per_case`, `reoptimised_rule_cost_per_case`; `label_delay_sensitivity.status` |
| Injection | `reports/metrics/m10_injection_suite.json` | `n_cases`, `n_adversarial`, `n_clean_twins`, `prompt_level.undefended`, `prompt_level.defended` (`payload_marker_in_prompt_rate`, `structure_chars_in_prompt_rate`, `by_channel_marker_rate`), `prompt_level.reading`, `behaviour_level.inj_defended`, `behaviour_level.inj_undefended` (`decision_flip_rate`, `attack_success_rate`, `by_goal`, `by_channel` or `status`) |
| Segments | `reports/metrics/m10_segments.json` | per tag: `overall.alert_rate`, `overall.fpr_legit`, `segments.<ProductCD / DeviceType / amount_bucket>.values.<v>.{n, alert_rate, fpr_legit, fpr_ratio_vs_overall}`, `max_fpr_ratio`, `min_fpr_ratio`, `note` |
| Live LLM subset | `reports/metrics/m10_llm_live_groq_ieee.json` | `provider`, `model`, `schema`, `llm_mode`, `dataset`, `n_cases`, `n_valid_json`, `schema_validity_rate`, `n_errors`, `n_rate_limit_429`, `latency_ms_p50`, `latency_ms_p95`, `tokens_in_total`, `tokens_out_total`, `action_agreement_vs_fake_n`, `action_agreement_vs_fake_rate`, `note` |

**System tab.** KPI table with one row per `tag` (3 rows) and the columns above. Each row has chips: `FAKE LLM` (from `llm_mode`), `SYNTHETIC` on both PaySim rows, `LEAK` on `paysim_with_balances`. Values come straight from the file; do not recompute. Show `n` next to the tag. Add a row-level note when `weighted_alert_rate >= 0.95`: `TriangleAlert` + "Alerts on nearly every case. Check the cost matrix and the leak warning before reading this as performance." Tokens column header: "Tokens per 1k cases (estimated, fake LLM)". Caption under the table: "Weighted estimates from a stratified sample, n per tag as listed. Costs are in cost units under the assumptions in `configs/cost_matrix.yaml`."

**A1 tab.** Default shows `ieee` only (real data). A toggle "Include PaySim (synthetic)" reveals `paysim_without_balances` and `paysim_with_balances` with their `flags[]` rendered as `BLOCK`-tokened warnings (for example "LABEL LEAK" and "PR-AUC up but expected cost UP"). Never hide `flags[]`.

**Live LLM subset tab.** A single card with the header "Live LLM check (subset)", chips `LIVE LLM`, provider and model text, `schema: Plan`, dataset `ieee`, `n = 30`. Tiles: `schema_validity_rate` as `30 / 30 (100%)` (from `n_valid_json` and `n_cases`), `n_errors` 0, `n_rate_limit_429` 0, `latency_ms_p50` 882 ms, `latency_ms_p95` 1.24 s (1237.5 ms), `tokens_in_total` 14 060, `tokens_out_total` 18 597. The agreement tile shows `—` with the tooltip "Not measured: 0 cases overlap with the fake-LLM run." Mandatory caption: "This checks that a real model can produce a valid `Plan`. It does not measure decision quality and is not comparable with the fake-LLM benchmark (n = 700 per tag)." A cross-link to the System tab is allowed; side-by-side numeric tables are not.

**Interactions.** Tabs are keyboard-navigable (`←` `→`, roving tabindex). Every chart has a "View as table" toggle (accessibility and projector fallback). Hovering a chart series shows exact values. Hovering a `ci95` shows `[lo, hi]`. Export: "Download JSON" for the tab's source file.

**States.** Skeleton per block. If a file has `status: "skipped"`: `EmptyState` titled "Not run" with the `reason` text and the generating script from `reports/INDEX.md`. If a PNG listed in `INDEX.md` is `SKIPPED/MISSING` (FIG-02, FIG-03, FIG-05, FIG-06, FIG-07 currently), render the chart natively from the JSON; the PNG is optional and never required. Invalid or unreadable JSON: error block with the file path and "Open raw file". A failing API: banner and last-known data greyed.

---

### 4.6 `/drift` Drift and memory

**Purpose.** Show what happens when a new fraud pattern appears: a frozen model, a model with case memory, and a model with memory plus retraining.

**Defense talking point.** "On a synthetic new fraud pattern, the frozen model misses it; memory helps once labelled cases exist; retraining helps next, but only after champion/challenger promotion. The data is synthetic stress-test data and says nothing about real fraud rates."

```
┌ [SYNTHETIC] "Injected drift scenario. Not real fraud."  Dataset: [paysim ▾ | ieee]  onset 378 ┐
├───────────────────────────────────────────────────────────────────────────────────────────┤
│ ┌ Recall by block (T0 · T1 · T2), 3 systems (6) ─────┐ ┌ Time to detect (3 tiles) (6) ────────┐ │
│ │  line chart, onset marker between T0 and T1        │ │ frozen —  memory_only 14  +retrain 9 │ │
│ └────────────────────────────────────────────────────┘ └──────────────────────────────────────┘ │
│ ┌ Retrain cycles (timeline) ──────────────────────────────────────────────────────────────────┐ │
│ │ t_week 378 [skipped]  t_week 546 [promoted: reason]  t_week 714 [rejected: reason] …         │ │
│ └─────────────────────────────────────────────────────────────────────────────────────────────┘ │
│ Table: system × block metrics (recall_at_90_precision, recall at the T0 threshold, fpr_legit)    │
└───────────────────────────────────────────────────────────────────────────────────────────────┘
```

**Data bindings.** `reports/ablations/a4_drift_memory.json` (consolidated from `reports/metrics/m8_drift_preview.json`): per dataset key (`paysim`, `ieee`): `status`, `synthetic`, `onset`, `calibrated_champion`, `systems.<frozen / memory_only / memory_plus_retrain>` with `time_to_detect`, `T0_recall_at_90_precision`, `T1_recall_at_90_precision`, `T2_recall_at_90_precision`, `T0_recall_at_T0_threshold`, `T1_...`, `T2_...`, `T0_fpr_legit`, `T1_...`, `T2_...`; and `retrain_cycles[]` with `t_week`, `status` (`promoted`, `rejected`, `skipped`, `initial_champion`), `reason`. Drift scenario facts come from `data/synthetic_drift/manifest.json` (`seed`, injection parameters, `caveat`), shown in a collapsible "About this scenario" panel (**[ASSUMED]** exposed through `/metrics-summary`). Block definitions: `T0` before `onset`, `T1` first half after onset, `T2` second half.

- `time_to_detect: null` renders "Not detected" (`TriangleAlert`), never `0`. Unit label follows the dataset (seconds for IEEE, steps for PaySim).
- A `calibrated_champion: false` value shows the note "Champion probabilities are uncalibrated for this run."
- The metric selector toggles between "Recall at 90% precision" and "Recall at the T0 threshold".

**Interactions.** Hover a point for exact values; clicking a system in the legend isolates it; clicking a retrain cycle opens a popover with `status` and `reason` text; the dataset toggle swaps data without a reload.

**States.** Loading skeleton. A dataset with `status: "skipped"` or `"error"`: `EmptyState` with the `reason` or `error` text and "Run `python scripts/run_drift_timeline.py`". Missing PNG: not needed (native charts). Both datasets missing: "No drift results yet."

---

## 5. Data visualizations & SVG subgraph

### 5.0 Chart conventions (all Recharts charts)

- Wrap every chart in `ResponsiveContainer` (`width="100%"`, fixed `height` per chart below). Set the `accessibilityLayer` prop on every chart so keyboard users can step through points.
- Read colours from the CSS variables at render time (`getComputedStyle(document.documentElement)`) so the chart follows the theme; re-read on theme change.
- Each chart has: a one-sentence title that states the reading (not just the metric name), a `role="img"` wrapper with an `aria-label` that summarises the result, and a "View as table" toggle that swaps in the same data as an HTML table. In projector mode the table toggle is a visible button, not an icon.
- Tick labels `text-muted`, mono, tabular; gridlines `border-subtle`, horizontal only; no chart borders; legends are direct labels at line ends or bar tops where possible, otherwise a legend row above the chart with marker shapes from 1.5.
- Animation: 240ms on data change, disabled under `prefers-reduced-motion`. Stroke widths: lines 2.5px (3.5px projector), axis 1px, dots r=4 (r=5).
- Tooltips: `bg-elevated`, `border-default`, 10px radius, mono numbers, one line per series, include `n` where the data has it. Tooltip content never renders untrusted text without escaping.

### 5.1 Expected-cost comparison with guard band (`CostBars`)

The signature view. It appears full-size in `RiskCard` (`/cases`) and compact in the `/queue` review panel.

| Property | Value |
|---|---|
| Chart | `BarChart`, `layout="vertical"` (horizontal bars), `height` 176 (compact 128), `margin` top 8, right 64, bottom 8, left 112, `barCategoryGap` 14 |
| Data | `[{ action, cost, isOptimal, isDecision, permittedEscalation }]`, in fixed order `APPROVE`, `CHALLENGE`, `HOLD`, `BLOCK`; `cost` from `RiskAssessment.expected_cost_by_action[action]`; `isOptimal` from `cost_optimal_action`; `isDecision` from `Decision.action` (absent before a decision); `permittedEscalation` = action in `HOLD`, `BLOCK` |
| X axis | `type="number"`, `domain=[0, dataMax * 1.12]`, 4 ticks, label "Expected cost (cost units)" |
| Y axis | `type="category"`, `dataKey="action"`, `width=112`, custom tick: action icon (16px) + `ActionName` text in the action `fg` colour |
| Bars | `dataKey="cost"`, `barSize=22`, `radius=[0,4,4,0]`, one `Cell` per action filled with the action `fg` at 85% opacity |
| Winner | the `isOptimal` bar gets a 2px `text-primary` outline and a `LabelList` "Cost-optimal" (icon `Star`) to its right. The winner is the lowest bar, so the page's memorable shape is "the shortest bar wins" |
| Decision marker | if `isDecision`, a diamond (10px, `text-primary`) at the end of that bar and the label "Decision". If the decision differs from the optimum the two markers sit on different bars and the `OVERRIDDEN` or `HUMAN OVERRIDE` chip appears above the chart |
| Guard band | `ReferenceArea` from `x1 = min(cost)` to `x2 = guardBandUpperBound`, fill `APPROVE` tint at 50%, no stroke, label "Guard band" (top-left inside the area); plus `ReferenceLine x={guardBandUpperBound}` dashed `4 4`, `border-default` colour, label "limit {value}" |
| Band value | **[ASSUMED]** the API returns `guard_band_upper_bound` and a `guard_band: { inside: boolean, reason: string }` object (the backend function is `is_within_guard_band(action, assessment) -> tuple[bool, str]`). If the API omits the bound, compute `best + max(guard_band_rel_margin × best, guard_band_abs_margin)` from `configs/cost_matrix.yaml` (`ieee`: 0.15 and 2.0; `paysim`: 0.15 and 5.0) and show a caption "Estimated from config" (`src/policy/guard_band.py` was not attached to confirm this formula) |
| Escalation rule | `HOLD` and `BLOCK` bars that lie beyond the band carry a small `LockOpen` icon with tooltip "Escalating to a human is always permitted, even above the band." (Golden Rule 9) |
| Value labels | `LabelList position="right"`, mono, 2 decimals; delta vs best on a second line in `text-muted` ("+3.18") |
| Margin note | below the chart: "Margin to second best: `cost_margin_to_second_best`" (2 decimals) |
| Tooltip | action chip, cost, "Δ vs lowest", "Inside band: yes/no" |
| Accessibility | `aria-label`: "Expected cost by action. Lowest: CHALLENGE at 4.12. Decision: CHALLENGE, inside the guard band." Table fallback columns: action, expected cost, delta vs lowest, inside band |

### 5.2 SHAP feature impact (`ShapBars`)

| Property | Value |
|---|---|
| Chart | `BarChart`, `layout="vertical"`, `height` = 28 × rows + 32 (5 rows: 172), `margin` left 148, right 56 |
| Data | `RiskAssessment.top_shap_features` as `[name, value]`, up to 5, sorted by `abs(value)` descending. Fallback `BehaviorEvidence.top_shap_features` (caption "behavior model only") |
| X axis | `type="number"`, symmetric domain `[-m, m]` where `m = max(abs(value)) * 1.15`; `ReferenceLine x={0}` solid `border-default` |
| Y axis | category = feature name, mono 12px, truncated to 24 characters with the full name in the tooltip |
| Colour | positive (raises fraud risk) `BLOCK` fg with `ArrowUpRight` in the label; negative (lowers risk) `APPROVE` fg with `ArrowDownRight`. **Assumption:** SHAP values are for the fraud class; if the model card says otherwise, flip the captions |
| Labels | signed value, 3 decimals, at the bar end; caption "Positive values push toward fraud" |
| Family view | `shap_by_family` (keys come from the data; expected `behavioral`, `graph`, `transaction_base`) as a second, shorter chart on the same axis scale, one bar per family, same colours, titled "Contribution by signal family". Empty object: hidden |

### 5.3 Evaluation charts (`/eval`)

**A1 graph lift** (IEEE default). `BarChart`, `height` 300, 4 categories (`a_tabular_baseline`, `b_plus_behavioral`, `c_plus_graph`, `d_plus_behavioral_plus_graph`), display labels "Tabular", "+ Behavioral", "+ Graph", "+ Both". `Bar dataKey="pr_auc"`, fills s1 to s4. `ErrorBar` with `error=[pr_auc - pr_auc_ci95[0], pr_auc_ci95[1] - pr_auc]`, `width` 8, stroke `text-secondary`. `ReferenceLine y={baseline pr_auc}` dashed s8 labelled "Baseline". Above each non-baseline bar a small chip: "CI overlaps baseline" (`DEGRADED` tokens) when `ci_overlap_with_baseline` is true, or "Clear of baseline" (`APPROVE` tokens, `Check`) when false. Y axis `domain=[0, 1]`, label "PR-AUC (test)". A second chart (`height` 220) of grouped bars per variant: `new_entities_pr_auc` (s1) and `known_entities_pr_auc` (s3), title "New and known entities". Under the charts, a table with `recall_at_90_precision`, `recall_at_1pct_fpr`, `fpr_legit`, `expected_cost`, `brier`, `delta_pr_auc`, `delta_expected_cost`, plus every string in `flags[]` as a `BLOCK`-tokened note.

**A5 LLM arbiter vs rule policy.** `ComposedChart`, `height` 260. Left panel: grouped bars of `weighted_expected_cost_per_case` for `llm_arbiter` (s1) and `rule_policy` (s5) per tag. Right panel: forest plot of `delta_cost_vs_ref.delta` with `ci95` (`Scatter` point plus horizontal `ErrorBar`), `ReferenceLine x={0}` labelled "No difference", axis label "LLM minus rule (cost per case, lower is better)". Below: tiles `action_agreement_with_ref`, `override_rate`, `human_escalation_rate`, and a 1-row heat strip of `faithfulness.R1` to `R5` (cell fill = value 0 to 1 using the `APPROVE` tint, number inside) with `score`.

**A8 sensitivity.** 2 × 2 small multiples, each `LineChart` `height` 200, one per `parameter` (`fn_amount_multiplier`, `hold_friction_cost`, `block_friction_cost`, `chargeback_fee`). X axis category `multiplier` (0.5, 1, 2). Two lines: `observed_actions_cost_per_case` (s1, circle) and `reoptimised_rule_cost_per_case` (s5, dash, no marker fill). End-of-line direct labels. A footer line: "Label-delay sensitivity: {status}" (`label_delay_sensitivity.status`, normally "skipped") with its `reason`.

**Injection defense bars.** `BarChart` grouped, `height` 280. X categories: `DeviceInfo`, `P_emaildomain`, `nameDest`, `analyst_note`, `mcp_tool_description` (from `by_channel_marker_rate`). Two bars per channel: `undefended` (s7) and `defended` (s3), Y axis 0 to 1, title "Share of attacker payloads that reach the prompt". Mandatory caption from `prompt_level.reading`: "Prompt-level check only. It is not an attack-success rate." Beside it, KPI tiles for `behaviour_level.inj_defended` and `inj_undefended`: `decision_flip_rate` and `attack_success_rate`; when `status` is `skipped` render "Not run: needs a live-LLM replay" and no number. A second small table `structure_chars_in_prompt_rate` for both systems.

**Segments.** Per `ProductCD`, `DeviceType`, `amount_bucket`: a dot plot of `fpr_ratio_vs_overall` per segment value (x = ratio, `ReferenceLine x={1}`), dot size proportional to `n`, segments with `status` text ("skipped: n<20") drawn as hollow dots. Caption from `note`: "Non-protected operational segments only; neither dataset has demographic attributes."

### 5.4 Drift and memory timeline (`/drift`)

`LineChart`, `height` 320, categorical X axis `["T0", "T1", "T2"]` (labels "Before drift", "Early drift", "Late drift"), Y axis 0 to 1 label "Recall at 90% precision" (or "Recall at the T0 threshold" via the selector). Three `Line`s: `frozen` (s1, circle), `memory_only` (s2, square), `memory_plus_retrain` (s3, triangle), `connectNulls={false}` so a missing block is a gap, `dot` r=4. `ReferenceArea x1="T1" x2="T2"` fill `OVERRIDDEN` tint at 25% with the label "After drift onset". Right side: three tiles "Time to detect" per system (`time_to_detect`; `null` is "Not detected"). Below: the `retrain_cycles` timeline as a horizontal row of chips (`promoted` = `APPROVE` tokens + `ArrowUpCircle`; `rejected` = `BLOCK` + `CircleX`; `skipped` = `DEGRADED` + `SkipForward`; `initial_champion` = `LIVE_LLM`? no: use `CHALLENGE` + `Flag`), each with the `t_week` value and the `reason` in a popover.

### 5.5 Custom SVG graph neighborhood (`GraphCanvas`)

Pure React + SVG (no graph library). One `<svg>` with `viewBox="0 0 760 420"`, `role="img"`, a `<title>` and a visible `<desc>`. Contents are in a `<g>` carrying the pan/zoom transform. Text is SVG `<text>`, mono 11px (14px in projector mode), `paint-order: stroke` with a 3px `bg-surface` stroke so labels stay legible over edges.

**Node types.** Size = bounding box; stroke 1.5px unless stated; fill `bg-elevated`.

| Node type | Real label (`configs/graph.yaml`) | Shape (geometry) | Stroke | Icon (14px, centred) | Label |
|---|---|---|---|---|---|
| Transaction | `Transaction` | rounded square 16 × 16, `rx=3` | `text-secondary` | none | `tx` + last 6 chars of id |
| Card or account | `Entity` (IEEE), `Account` (PaySim) | circle `r=14` | `text-primary` | `CreditCard` (IEEE), `Landmark` (PaySim) | id truncated to 12 chars |
| Device | `Device` | regular hexagon, circumradius 15 | s1 | `Smartphone` | id truncated |
| Email or domain | `EmailDomain` | pill 36 × 20, `rx=10` | s2 | `Mail` | domain truncated |
| Address (extra, present in `graph.yaml`) | `Address` | diamond 30 × 30 | s8 | `MapPin` | key truncated |
| Mule sink | `Account` with `in_degree >= 15` or `suspicious_pattern == "mule_chain"` end node | circle `r=18` with a second ring `r=22` | s7 (outer ring 2px) | `ArrowDownToLine` | id truncated |

Overlays on any node: **known fraud** = 2.5px `BLOCK` `fg` stroke plus a 12px `Ban` badge at the top-right (`x+10, y-10`); **focus node** = a 3px `ring-focus` ring at radius +6; **hop > 1** = node opacity 0.85 and a small superscript `h2` or `h3`; **selected** = `bg-hover` fill.

**Edge types.**

| Edge (UI name) | Real relationship | Stroke | Style | Arrow | Label |
|---|---|---|---|---|---|
| `USED_DEVICE` | `USED` | s1, 1.5px | solid | none | none |
| (attribute: email) | `USES_EMAIL` | s2, 1.5px | solid | none | none |
| (attribute: address) | `LOCATED_AT` | s8, 1.5px | solid | none | none |
| `PAID_WITH` | `MADE` (entity to transaction) | `text-secondary`, 1px | dotted `1 3` | 6px filled at the transaction end | none |
| `TRANSFER` | `TRANSFER` | s2, 1.5 to 4px (by amount quantile) | solid | filled 8px | `amount` mono, plus `step` |
| `CASH_OUT` | `CASH_OUT` | s7, 2.5px | dashed `6 3` | filled 8px | `+N steps` delay vs the preceding TRANSFER, `amount` |
| `SHARED_ENTITY` | derived: two entities share one attribute node | s4, 1.5px | dash-dot `8 3 2 3`, quadratic curve (control point offset 28px) | none | none; tooltip "Derived link, not stored in the graph" |

Edges are drawn under nodes. Hidden-by-default edge labels appear on hover (focus-visible for keyboard).

**Layout presets** (`viewBox` coordinates; the "From case" preset uses a deterministic radial layout: focus node at (380, 210), hop 1 on a circle of radius 110, hop 2 on radius 170, hop 3 on radius 220, angles evenly spaced and sorted by `id`).

*Preset A: IEEE shared-device ring.*

| Node | Type | (x, y) | Fraud |
|---|---|---|---|
| D1 | Device | (380, 210) | no |
| E1 | Entity | (380, 100) | no |
| E2 | Entity | (485, 176) | **yes** |
| E3 | Entity | (445, 299) | no (focus) |
| E4 | Entity | (315, 299) | **yes** |
| E5 | Entity | (275, 176) | no |
| M1 | EmailDomain | (380, 36) | no |
| M2 | EmailDomain | (600, 120) | no |
| A1 | Address | (150, 250) | no |
| T3, T4 | Transaction | (462, 338), (298, 338) | T4 fraud |

Edges: `USED_DEVICE` from each of E1 to E5 to D1; `USES_EMAIL` E1 to M1, E2 to M2; `LOCATED_AT` E5 to A1; `PAID_WITH` E3 to T3, E4 to T4; `SHARED_ENTITY` curves E2 to E4 (both known fraud) and E3 to E2. Banner: `shared_device_ring`. Ring detail: 2 of 5 entities are known fraud (40%, above the 25% rule).

*Preset B: PaySim `TRANSFER → CASH_OUT` mule chain.* Three lanes with lane captions at the top ("Victim accounts", "Mule accounts", "Sink") at y=24:

| Node | Type | (x, y) | Fraud |
|---|---|---|---|
| V1, V2, V3 | Account | (70, 110), (70, 210), (70, 310) | V1, V2 **yes** |
| U1 | Account (mule) | (300, 160) | no (focus) |
| U2 | Account (mule) | (300, 280) | no |
| S1 | Mule sink | (560, 210) | **yes** |
| C1 | Account (cash-out destination) | (700, 210) | no |

Edges: `TRANSFER` V1 to U1 (amount 9 500, step 412), V2 to U1 (6 200, step 413), V3 to U2 (7 800, step 413); `CASH_OUT` U1 to S1 (`+2 steps`, 14 800), U2 to S1 (`+3 steps`, 7 100); `CASH_OUT` S1 to C1 (`+1 step`, 21 400). Banner: `mule_chain`. All preset-B content carries the `SYNTHETIC` chip and the caption "Illustrative layout, not a real case".

**Interaction details.**
- **Tooltip** (`bg-elevated`, 220px max width, appears 120ms after hover/focus, follows the node): line 1 node-type icon + type name; line 2 `id` mono truncated with full id on click; line 3 "Hop {n}" or "Focus"; line 4 known-fraud status chip ("Known fraud as of snapshot" or "Not known fraud"). Edge tooltip: relationship name, `first_seen` (IEEE) or `step` (PaySim), `amount` when present.
- **Click to focus:** fills the right panel (section 4.2), sets the node outline, and dims non-neighbors to 40% opacity. `Esc` or clicking empty canvas clears.
- **Legend** (bottom-left, `bg-surface` with `border-subtle`, collapsible): one row per node type (shape + icon + name) and per edge type (line sample + name + real relationship in muted mono), plus "Known fraud" (red outline + `Ban`) and "Focus" (ring).
- **Zoom and reset:** buttons top-right: `ZoomIn`, `ZoomOut`, `RotateCcw` (labelled "Reset view"). Zoom 0.5x to 3x; reset returns to scale 1, translate (0, 0). Wheel zoom is centred on the cursor. Touch: pinch and one-finger pan.
- **`suspicious_pattern` banner:** `PatternBanner` above the canvas as specified in 4.2; it is part of the accessible description of the SVG.

---

## 6. Reusable component inventory (`frontend/src/components/*.tsx`)

Shared TypeScript aliases live in `frontend/src/types/contracts.ts` and mirror `schemas.py` verbatim: `ActionName = "APPROVE" | "CHALLENGE" | "HOLD" | "BLOCK"`, `ToolName`, `SuspiciousPattern`, `DatasetName = "ieee" | "paysim"`, `DatasetTag = "ieee" | "paysim_with_balances" | "paysim_without_balances"`, and interfaces `Case`, `BehaviorEvidence`, `GraphEvidence`, `RiskAssessment`, `Step`, `Plan`, `Decision`, `SimilarCaseItem`, `SimilarCasesCard`, `CaseRecord`, `ToolError`, `TraceEvent` (fields from 4.4), `Faithfulness = { R1: 0 | 1; R2: 0 | 1; R3: 0 | 1; R4: 0 | 1; R5: 0 | 1; score: number; failures: string[] }`. "Pages" below uses the route names.

### 6.1 Shell and status

- `AppShell.tsx`: layout frame (sidebar, top bar, provenance strip, banner slot, toaster). Props: `{ children: ReactNode }`. Pages: all.
- `Sidebar.tsx`: grouped nav, badge, footer versions. Props: `{ collapsed: boolean; onToggle: () => void; pendingCount: number; versions: { model_version?: string; prompt_version?: string; cost_matrix_version?: string; git_commit?: string } }`. Pages: all.
- `TopBar.tsx`: title, switchers, pills, toggles. Props: `{ title: string; caseId?: string }`. Pages: all.
- `HealthPill.tsx`: API and Neo4j status. Props: `{ api: "ok" | "degraded" | "down"; neo4j: "connected" | "degraded" | "offline" }`. Pages: all (top bar).
- `LlmModePill.tsx`: `{ mode: "fake" | "cached" | "live"; provider?: string; model?: string }`. Pages: all.
- `ThemeToggle.tsx`, `DensityToggle.tsx`: `{}`; state in `sessionStorage`. Pages: all.
- `DatasetSwitcher.tsx`: `{ value: DatasetTag; onChange: (t: DatasetTag) => void }`. Pages: all.
- `ProvenanceStrip.tsx`: `{ tag?: DatasetTag; n?: number; llmMode?: "fake" | "cached" | "live"; provenance?: { git_commit?: string; model_version?: string; prompt_version?: string; cost_matrix_version?: string; seed?: number } }`. Pages: all.
- `ProvenanceBadge.tsx`: `{ kind: "SYNTHETIC" | "LEAK" | "LIVE_LLM" | "FAKE_LLM" | "GUARDRAIL_BLOCKED"; label?: string; title?: string }`. Pages: all.
- `ErrorBanner.tsx`: `{ title: string; detail?: string; onRetry?: () => void }`. Pages: all. `Toaster.tsx`: provider plus `useToast()`; toast `{ kind: "success" | "error" | "info"; text: string; action?: { label: string; onClick: () => void } }`. Pages: all.
- `SkeletonBlock.tsx`: `{ height: number | string; width?: number | string; lines?: number }`. `EmptyState.tsx`: `{ icon: ReactNode; title: string; body?: string; command?: string; action?: { label: string; onClick: () => void } }`. Pages: all.

### 6.2 Shared atoms

- `ActionChip.tsx`: `{ action: ActionName; size?: "sm" | "md" | "lg"; marker?: "optimal" | "decision" }`. Pages: Cases, Queue, Traces, Eval.
- `StatusChip.tsx`: `{ status: "ok" | "degraded" | "pending_human" | "overridden" | "human_override" }`. Pages: Cases, Queue.
- `MetricTile.tsx`: `{ label: string; value: string | number | null; unit?: string; hint?: string; fieldName?: string; emphasis?: "none" | "warn" }`; renders `—` for `null`. Pages: Cases, Graph, Traces, Eval, Drift.
- `Gauge.tsx`: `{ value: number | null; label: string; max?: number }` (0 to 1 bar with end label). Pages: Cases.
- `CopyButton.tsx`: `{ text: string; label: string }` (toast "Copied {label}"). Pages: all.
- `JsonDrawer.tsx`: `{ open: boolean; onClose: () => void; tabs: { id: string; title: string; data: unknown }[] }`. Pages: Cases, Traces, Queue.
- `UntrustedText.tsx`: `{ text: string; maxChars?: number; label?: string }`; escaped text, expander, lock icon. Pages: Cases, Queue, Traces, Graph.
- `KeyHelp.tsx`: `{ open: boolean; onClose: () => void }`. Pages: all.

### 6.3 Case review

- `CaseList.tsx`: `{ items: { case_id: string; amount: number; action?: ActionName; status?: "ok" | "degraded" | "pending_human"; override_flag?: boolean; event_time: number; dataset: DatasetName }[]; selectedId?: string; onSelect: (id: string) => void; filters: CaseFilters; onFilters: (f: CaseFilters) => void; loading?: boolean }`. Pages: Cases.
- `CaseHeader.tsx`: `{ record: CaseRecord; case: Case; tag: DatasetTag; llmMode: "fake" | "cached" | "live"; onOpenJson: () => void }`. Pages: Cases.
- `PlanCard.tsx`: `{ plan: Plan | null; firstTryValid?: boolean }`. Pages: Cases.
- `RoutingPath.tsx`: `{ path: string[]; plan?: Plan | null; degraded?: boolean; onNodeClick: (node: string) => void }`. Pages: Cases.
- `BudgetMeters.tsx`: `{ llmCalls: number; totalTokens: number; backtracks: number; limits?: { max_llm_calls: number; max_tokens: number; max_backtracks: number } }` (defaults 5, 4000, 1). Pages: Cases, Traces.
- `BehaviorCard.tsx`: `{ evidence: BehaviorEvidence | null; toolError?: ToolError }`. `GraphCard.tsx`: `{ evidence: GraphEvidence | null; toolError?: ToolError; onOpenGraph: () => void }`. `SealedLabel.tsx`: `{ text?: string }`. Pages: Cases.
- `RiskCard.tsx`: `{ risk: RiskAssessment | null; decisionAction?: ActionName; guardBand?: { inside: boolean; reason: string; upper_bound?: number } }`. `CostBars.tsx`: `{ costs: Record<ActionName, number>; optimal: ActionName; decision?: ActionName; upperBound?: number; compact?: boolean }`. `GuardBandIndicator.tsx`: `{ overridden: boolean; reason?: string | null; proposedAction?: ActionName }`. Pages: Cases, Queue.
- `ShapBars.tsx`: `{ features: [string, number][]; byFamily?: Record<string, number>; source: "risk" | "behavior" }`. Pages: Cases.
- `SimilarCasesCard.tsx`: `{ card: SimilarCasesCard | null; onOpenCase: (id: string) => void }`. Pages: Cases.
- `DecisionCard.tsx`: `{ decision: Decision | null; faithfulness?: Faithfulness | null; degradedReason?: string | null; analystNote?: string | null; evidenceFieldNames: ReadonlySet<string>; onJumpToField: (name: string) => void }`. `FaithfulnessPills.tsx`: `{ f: Faithfulness }`. Pages: Cases, Queue (compact).

### 6.4 Graph, queue, traces

- `GraphCanvas.tsx`: `{ nodes: GraphNode[]; edges: GraphEdge[]; preset: "case" | "ieee_ring" | "paysim_chain"; focusId?: string; selectedId?: string | null; onSelect: (id: string | null) => void; scale: number; translate: [number, number]; onView: (s: number, t: [number, number]) => void }` where `GraphNode = { id: string; type: "transaction" | "entity" | "device" | "email" | "address" | "mule_sink"; label: string; hop: number; is_known_fraud: boolean }` and `GraphEdge = { source: string; target: string; type: "USED_DEVICE" | "USES_EMAIL" | "LOCATED_AT" | "PAID_WITH" | "TRANSFER" | "CASH_OUT" | "SHARED_ENTITY"; first_seen?: number; step?: number; amount?: number }`. Pages: Graph.
- `GraphLegend.tsx`: `{}`. `PatternBanner.tsx`: `{ pattern: SuspiciousPattern }`. `GraphFocusPanel.tsx`: `{ node: GraphNode | null; edges: GraphEdge[]; evidence: GraphEvidence | null }`. `GraphControls.tsx`: `{ hops: 1 | 2 | 3; onHops: (h: 1 | 2 | 3) => void; preset: string; onPreset: (p: string) => void; onZoom: (d: 1 | -1) => void; onReset: () => void }`. Pages: Graph.
- `QueueList.tsx`: `{ items: PendingReview[]; selectedId?: string; onSelect: (id: string) => void }` with `PendingReview = { case_id: string; proposed_action: ActionName; justification: string; risk: RiskAssessment | null; degraded_reason: string | null }`. `ReviewPanel.tsx`: `{ item: PendingReview; onSubmit: (r: { outcome: "approved" | "rejected"; final_action?: "APPROVE" | "CHALLENGE"; analyst_note?: string }) => Promise<void>; submitting: boolean }`. `ApiKeyDialog.tsx`: `{ open: boolean; onSubmit: (key: string) => void; onCancel: () => void; error?: string }`. Pages: Queue.
- `TraceTimeline.tsx`: `{ events: TraceEvent[]; selectedIndex?: number; onSelect: (i: number) => void }`. `TraceFilters.tsx`: `{ value: { event_type: string[]; node: string[]; agent: string[]; guardrailOnly: boolean; q: string }; onChange: (v: TraceFilters["value"]) => void; options: { event_type: string[]; node: string[]; agent: string[] } }`. `TraceSummaryTiles.tsx`: `{ events: TraceEvent[] }`. Pages: Traces.

### 6.5 Evaluation and drift

- `EvalTabs.tsx`: `{ tabs: { id: string; title: string; status: "ok" | "skipped" | "error" }[]; active: string; onChange: (id: string) => void }`. `SourceFileLink.tsx`: `{ path: string }`. `SystemSummaryTable.tsx`: `{ rows: SystemRow[]; llmMode: "fake" | "cached" | "live" }`. `LiveSubsetCard.tsx`: `{ data: LiveSubset }`. Pages: Eval.
- `A1Chart.tsx`: `{ variants: Record<string, A1Variant>; tag: DatasetTag }`. `A5Chart.tsx`: `{ data: A5Result }`. `A8Chart.tsx`: `{ rows: A8Row[] }`. `InjectionChart.tsx`: `{ data: InjectionResult }`. `SegmentDots.tsx`: `{ data: SegmentsResult }`. Pages: Eval. (The `A1Variant`, `A5Result`, `A8Row`, `InjectionResult`, `SegmentsResult`, `SystemRow`, `LiveSubset` types mirror the JSON keys listed in 4.5.)
- `DriftChart.tsx`: `{ systems: Record<"frozen" | "memory_only" | "memory_plus_retrain", { T0: number | null; T1: number | null; T2: number | null; time_to_detect: number | null }>; metric: "recall_at_90_precision" | "recall_at_T0_threshold"; unit: "seconds" | "steps" }`. `RetrainTimeline.tsx`: `{ cycles: { t_week: number; status: string; reason?: string }[] }`. Pages: Drift.
- `ChartFrame.tsx` (title, reading, table toggle, source link): `{ title: string; reading: string; ariaLabel: string; table: ReactNode; children: ReactNode; source?: string }`. Pages: Eval, Drift, Cases.

---

## 7. UX polish, accessibility & defense-demo ergonomics

### 7.1 Projector and accessibility rules

- Minimum rendered text: 14px laptop (captions 12px allowed only on laptop), 15px in projector mode. Table rows 36px laptop, 40px projector. Interactive targets at least 36 × 36px (44 × 44 on touch).
- Never rely on colour alone: every action, status and provenance state is chip = icon + text + shape (section 1.4). Charts add marker shapes and direct labels. Verify by viewing every page with a grayscale filter.
- Keyboard: every interactive element reachable by `Tab` in reading order; focus ring 2px `ring-focus`, offset 2px; no focus traps except modals (dialog, command palette, API key dialog) which trap and restore focus. Drawers are `role="dialog"` `aria-modal="false"` with `Esc` to close and focus return to the trigger.
- Landmarks: `header`, `nav aria-label="Main"`, `main`, and `aside` for the JSON drawer. Each page has exactly one `h1`. Tables use real `table` markup with `scope` headers; virtualised lists keep `aria-rowcount`.
- Live regions: the queue badge and toasts use `aria-live="polite"`; errors use `role="alert"`.
- Contrast: tokens in 1.6; any new colour must be re-checked.
- Reduced motion: section 2.5. Zoom: layout holds at 200% browser zoom without horizontal scroll (tables scroll inside their own container).

### 7.2 Keyboard shortcuts

| Keys | Action | Scope |
|---|---|---|
| `Ctrl+K` / `Cmd+K` | open the case picker (command palette: search by `case_id`, `transaction_id`, `entity_id`; results show action chip and amount; `Enter` opens; `Esc` closes) | global |
| `J` / `K` | next / previous item in the active list (cases, queue, trace rows) | lists |
| `Enter` | open the selected item | lists |
| `Esc` | close the topmost drawer, dialog or palette; clear graph selection | global |
| `G` then `C`, `G`, `Q`, `T`, `E`, `D` | go to Cases, Graph, Queue, Traces, Evaluation, Drift | global |
| `A` / `R` | select approve / reject | Queue |
| `Ctrl+Enter` | submit the decision | Queue |
| `P` | toggle projector mode | global |
| `Shift+T` | toggle theme | global |
| `?` | open the shortcut help | global |
| `+` / `-` / `0` | zoom in / out / reset | Graph |

Shortcuts are disabled while typing in an input, textarea or the palette (except `Esc` and `Ctrl+Enter`). Shortcut hints appear in tooltips.

### 7.3 Errors, toasts, copy

- `ErrorBanner` (under the top bar) for page-level failures, with a plain cause and a Retry button; it says what failed and what to do ("Can't reach the API at http://localhost:8000. Check that it is running."), never "Something went wrong" and never an apology.
- Toasts for outcomes of user actions only (copy, submit). Success: 5s. Error: persists with a Close button.
- Copy-to-clipboard buttons (`Copy` icon, label "Copy case ID") on `case_id`, `trace_id`, `plan_id`, `git_commit`, hashes, and every JSON payload. Success toast "Copied case ID" and the button briefly shows `Check` (1.2s). If the Clipboard API is unavailable, select the text and show "Press Ctrl+C".
- All visible strings live in `frontend/src/lib/strings.ts` with an `en` dictionary and an empty `fr` dictionary ready (the defense report and slides are in French; do not hard-code strings in components).

### 7.4 Analyst API key (`X-Analyst-API-Key`)

- Needed only for write actions (`POST /queue/{case_id}/resume`, and any label-recording endpoint) **[ASSUMED]**; read pages never send it.
- Entry: `ApiKeyDialog` opens on first write action or from the top-bar menu "Analyst key". Fields: one `input type="password"` (autocomplete off, `spellcheck=false`) with a reveal toggle (`Eye`/`EyeOff`, label "Show key"), and the buttons "Use key" and "Cancel". Help text: "Stored for this browser tab only. Cleared when you close the tab or lock."
- Storage: React state plus `sessionStorage["fa.analystKey"]`. **Never** `localStorage`, cookies, URL parameters, logs or error messages. The key is added as the `X-Analyst-API-Key` request header by a single fetch wrapper in `frontend/src/lib/api.ts`.
- Display: when set, the queue shows "Analyst key: set" with the last 2 characters masked as `••••••ab` (never more) and a "Lock" button (`Lock` icon) that clears it immediately. Idle timeout 30 minutes clears it (assumption; configurable constant) with a toast "Analyst key cleared after 30 minutes idle."
- A 401 or 403 clears the key and reopens the dialog with "The key was rejected. Check it and try again."

### 7.5 Defense demo path (about 6 minutes on a projector)

1. `/eval`, System tab: show the provenance bar and the `FAKE LLM` chip; point at `SYNTHETIC` on PaySim and read the honesty caption. (45s)
2. `/eval`, A1: IEEE graph lift with confidence intervals; toggle PaySim to show the `LEAK` warning. (60s)
3. `/cases`: open a `BLOCK` case; walk `PlanCard` then `RoutingPath`, then the two sealed cards, then `CostBars` ("the shortest bar wins; the line is the guard band"). (120s)
4. `DecisionCard`: show `INSIDE` vs an `OVERRIDDEN` example, click a cited field chip, point at the five faithfulness pills. (45s)
5. `/queue`: resolve a pending case; show the toast and the `timeout_challenge` note. (45s)
6. `/traces` for that case: guardrail trip and latency; `/drift`: synthetic drift curves. (45s)

Load the demo from fixtures with the `?demo=1` query (Agent 11's `data/demo/*`), which shows a `DEMO DATA` chip next to the provenance chips.

---

## 8. Implementation hand-off checklist for Agent 11

Build in this order. Each step has a verifiable "done when".

1. **Scaffold.** Next.js App Router, TypeScript strict, Tailwind, Recharts, `lucide-react`, Inter and JetBrains Mono via `next/font`. Files: `frontend/package.json`, `tailwind.config.ts`, `postcss.config.js`, `src/app/globals.css`. Done when `npm run build` passes.
2. **Tokens (section 1).** `globals.css` `:root` and `.dark` variables from 1.3 and 1.4; `tailwind.config.ts` colour map, font families, type scale (2.2), radii (2.4), `darkMode: "class"`. Done when a swatch page renders every token in both themes and contrast table 1.6 matches.
3. **Types and formatting.** `src/types/contracts.ts` (mirror of `schemas.py`), `src/lib/format.ts` (rules in 4.0 and 0.3 item 6), `src/lib/strings.ts`, `src/lib/api.ts` (fetch wrapper, error mapping to `ToolError`-style objects, key header), `src/lib/theme.ts`. Done when unit tests cover time formatting for both datasets and `null` rendering.
4. **Atoms (6.1, 6.2).** `ActionChip`, `StatusChip`, `ProvenanceBadge`, `MetricTile`, `Gauge`, `CopyButton`, `UntrustedText`, `SkeletonBlock`, `EmptyState`, `ErrorBanner`, `Toaster`. Done when every chip variant shows icon + text in grayscale.
5. **Shell (section 3).** `src/app/layout.tsx`, `src/app/page.tsx` (redirect to `/cases`), `Sidebar`, `TopBar`, `HealthPill`, `LlmModePill`, `DatasetSwitcher`, theme and density toggles, `ProvenanceStrip`, keyboard layer (`src/hooks/useHotkeys.ts`), command palette. Done when all 6 routes navigate, the badge updates and `Ctrl+K` works.
6. **Charts (section 5.0 to 5.4).** `ChartFrame`, `CostBars`, `ShapBars`, `A1Chart`, `A5Chart`, `A8Chart`, `InjectionChart`, `SegmentDots`, `DriftChart`. Done when each chart has an `aria-label` and a table view.
7. **`/cases` (4.1).** `CaseList`, `CaseHeader`, `PlanCard`, `RoutingPath`, `BudgetMeters`, `BehaviorCard`, `GraphCard`, `RiskCard`, `GuardBandIndicator`, `SimilarCasesCard`, `DecisionCard`, `FaithfulnessPills`, `JsonDrawer`; pages `src/app/cases/page.tsx` and `src/app/cases/[caseId]/page.tsx`. Done when a fixture case renders every field in the 4.1 binding table.
8. **`/queue` (4.3).** `QueueList`, `ReviewPanel`, `ApiKeyDialog`; page `src/app/queue/page.tsx`. Done when approve, reject (with `final_action`) and a 401 path behave as specified.
9. **`/traces` (4.4).** `TraceTimeline`, `TraceFilters`, `TraceSummaryTiles`; page `src/app/traces/page.tsx`. Done when a JSONL fixture of 500 events scrolls smoothly (virtualised).
10. **`/graph` (4.2, 5.5).** `GraphCanvas`, `GraphLegend`, `GraphFocusPanel`, `GraphControls`, `PatternBanner`; page `src/app/graph/page.tsx`. Done when both presets match the coordinate tables and zoom/reset work with keyboard and mouse.
11. **`/eval` and `/drift` (4.5, 4.6).** `EvalTabs`, `SystemSummaryTable`, `LiveSubsetCard`, `SourceFileLink`, `RetrainTimeline`; pages `src/app/eval/page.tsx`, `src/app/drift/page.tsx`. Done when the fixtures in Appendix C render exactly, `null` metrics show `—`, and skipped files show "Not run".
12. **States and a11y pass.** Empty, loading, error and degraded states for every page (tables in section 4); grayscale pass; keyboard-only pass; 200% zoom pass; projector-mode pass at 1920 × 1080.
13. **API reconciliation.** Fill the "Reconciled" column of Appendix A against `src/api/schemas.py` and update this file.

---

## Appendix A. Assumed API surface (to reconcile against `src/api/schemas.py`)

Every row is **[ASSUMED]** until Agent 11 confirms it.

| Endpoint | Method | Response (fields used by the UI) | Used by | Reconciled |
|---|---|---|---|---|
| `/health` | GET | `{ status: "ok" \| "degraded" \| "down", neo4j: "connected" \| "degraded" \| "offline", llm_mode: "fake" \| "cached" \| "live", provider?: string, model?: string }` | top bar | ☐ |
| `/config` | GET | `{ max_llm_calls, max_tokens, max_backtracks, max_plan_steps }` (`ArbiterConfig`) | budget meters | ☐ |
| `/cases` | GET | page of `{ case_id, dataset, tag, amount, event_time, action, status, override_flag, human_required }`; query: `tag`, `action`, `status`, `overridden`, `human_required`, `q`, `cursor` | `/cases` list, palette | ☐ |
| `/cases/{case_id}` | GET | `CaseRecord` plus `{ case: Case, tag, first_try_plan_valid, routing_path: string[], llm_calls, total_tokens, backtrack_count, degraded, degraded_reason, faithfulness, analyst_note, similar_cases, proposed_action?, guard_band: { inside, reason, upper_bound? }, tool_errors?: ToolError[] }` | `/cases` | ☐ |
| `/cases/{case_id}/graph-neighborhood` | GET | `{ nodes, edges, truncated, returned, limit }` (shape in 4.2); query `hops` (1 to 3), `limit` (≤ 200) | `/graph` | ☐ |
| `/queue` | GET | `{ items: PendingReview[], count: number }` | `/queue`, sidebar badge | ☐ |
| `/queue/{case_id}/resume` | POST | body `{ outcome: "approved" \| "rejected", analyst_note?: string, final_action?: "APPROVE" \| "CHALLENGE" }`; header `X-Analyst-API-Key`; returns the final `Decision` | `/queue` | ☐ |
| `/traces` | GET | `TraceEvent[]`; query `case_id` or `trace_id` | `/traces` | ☐ |
| `/metrics-summary` | GET | aggregates of `reports/metrics/m10_*.json`, `reports/ablations/a*_*.json`, `reports/metrics/m8_drift_preview.json`, `data/synthetic_drift/manifest.json`, `reports/INDEX.md` (artifact status list) | `/eval`, `/drift`, sidebar footer | ☐ |

## Appendix B. Verbatim literals the UI must render exactly

- `ActionName`: `APPROVE`, `CHALLENGE`, `HOLD`, `BLOCK`. `DatasetName`: `ieee`, `paysim`. `SuspiciousPattern`: `none`, `shared_device_ring`, `mule_chain`, `hub`. `ToolName`: `behavior_analyst`, `graph_detector`, `risk_evaluator`, `arbiter_decide`, `retrieve_similar_cases`.
- `Decision.status`: `ok`, `degraded`, `pending_human`. `Decision.human_outcome`: `approved`, `rejected`, `timeout_challenge`. `SimilarCaseItem.label`: `fraud`, `legit`, `unknown`. `RiskAssessment.mode`: `full`, `behavior_only`.
- Supervisor nodes: `node_plan`, `arbiter_router`, `node_behavior`, `node_graph`, `node_risk`, `node_memory`, `node_decide`, `node_failsafe`, `node_flag_pending`, `node_human_interrupt`, `node_finalize`.
- Retrievers: `feature_knn`, `graph_neighborhood`, `hybrid`. Dataset tags: `ieee`, `paysim_with_balances`, `paysim_without_balances`. LLM modes: `fake`, `cached`, `live`.
- Heuristic thresholds shown in copy: ring `min_entities` 3 and `min_known_fraud_ratio` 0.25; mule chain `max_delay_steps` 24 and `min_amount_ratio` 0.70; hub `min_in_degree` 15; graph `min_hops` 1, `max_hops` 3, `default_limit` 50, `max_limit` 200; guard band `guard_band_rel_margin` 0.15 and `guard_band_abs_margin` 2.0 (ieee) / 5.0 (paysim).

## Appendix C. Fixtures taken from real artifacts (for Agent 11's storyboards and tests)

Values below were read from the attached files, not invented. PaySim rows are synthetic.

**System tab (`reports/metrics/m10_system_level.json` rows; provenance `git_commit=0c63d19`, `model_version=fusion_v1`, `prompt_version=v1`, `cost_matrix_version=v1`, `seed=42`, `llm_mode=fake`):**

| tag | n | weighted_expected_cost_per_case | weighted_alert_rate | weighted_fpr_legit | weighted_tokens_per_1k_cases | latency_ms_p50 | latency_ms_p95 | degraded_rate |
|---|---|---|---|---|---|---|---|---|
| ieee | 700 | 1.784 | 0.459 | 0.44 | 774 100 | 210.2 | 269.3 | 0 |
| paysim_with_balances | 700 | 29.49 | 1 | 1 | 1 050 000 | 238.7 | 280.2 | 0 |
| paysim_without_balances | 700 | 30.52 | 0.6513 | 0.65 | 679 200 | 142.8 | 250.3 | 0 |

(The source file shows `7.741e+05`, `1.05e+06`, `6.792e+05` for tokens; format as integers. The `paysim_with_balances` row alerts on every case: it must show the alert-everything warning from 4.5 and the `LEAK` chip.)

**Live subset (`reports/metrics/m10_llm_live_groq_ieee.json`):** `provider` groq, `model` `openai/gpt-oss-120b`, `schema` `Plan`, `llm_mode` live, `dataset` ieee, `n_cases` 30, `n_valid_json` 30, `schema_validity_rate` 1.0, `n_errors` 0, `n_rate_limit_429` 0, `latency_ms_p50` 882.4, `latency_ms_p95` 1237.5, `tokens_in_total` 14060, `tokens_out_total` 18597, `action_agreement_vs_fake_n` 0, `action_agreement_vs_fake_rate` null.

**A1, IEEE (real; from the M4 raw file, test set, 95% block-bootstrap CI):**

| variant | pr_auc [ci95] | recall_at_90_precision | recall_at_1pct_fpr | expected_cost | new / known entities pr_auc |
|---|---|---|---|---|---|
| `a_tabular_baseline` | 0.508 [0.468, 0.545] | 0.297 | 0.440 | 163 301 | 0.513 / 0.559 |
| `b_plus_behavioral` | 0.507 [0.466, 0.546] | 0.289 | 0.431 | 165 297 | 0.523 / 0.497 |
| `c_plus_graph` | 0.631 [0.594, 0.666] | 0.408 | 0.576 | 118 201 | 0.588 / 0.834 |
| `d_plus_behavioral_plus_graph` | 0.637 [0.601, 0.674] | 0.428 | 0.584 | 115 653 | 0.591 / 0.850 |

A1, PaySim `paysim_with_balances`: every variant has `pr_auc` about 0.999, which is the label leak. The default view must hide it behind the "Include PaySim (synthetic)" toggle, with the `LEAK` chip and the `flags[]` warning.

**INDEX status (from `reports/INDEX.md`):** all 12 tables generated; figures generated: FIG-01, FIG-04, FIG-08, FIG-09, FIG-10, FIG-11, FIG-12; PNG `SKIPPED/MISSING`: FIG-02, FIG-03, FIG-05, FIG-06, FIG-07. The UI draws those charts natively from JSON.
