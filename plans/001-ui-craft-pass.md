# UI craft pass

**Status:** executed on 2026-11-30  
**Flags:** `TOUCHES-DS` — updates the token source in `web/style.css`; no owner decision is required.  
**Canon:** UNSLOP `public-2026.11.06-1`, index checksum `2ff9cedd3abd8868acb8ea7c4fffa3b32cd6ed6971788ad3aca4a1a8d19ab78f`  
**Detector:** `sha256:1eba5755fcb3565c2560c4099040fb0dda65958119e2a15c0f7a5996f07f5eb3` (unbound detector findings; the skill-only install has no routed checksum helper)

## Contract and evidence

| Requirement | Origin | Status | Surface / role | Verification |
|---|---|---|---|---|
| Use the unslop extension to improve the project UI | Current user request | accepted | Entire browser interface | Re-run detector and compare rendered before/after screenshots |
| Preserve querying, uploads, evaluations, chunk browsing, downloads, and dynamic result states | Existing application behavior in `web/index.html` and `web/app.js` | inherited | Forms, buttons, links, result/evidence/evaluation/chunk regions | Existing Python tests plus DOM/interaction smoke checks |
| Preserve light and dark themes | Existing `color-scheme` and `prefers-color-scheme` contract in `web/style.css` | inherited | Root color tokens | Render and inspect both themes separately |
| Prefer hierarchy and spacing over decoration | UNSLOP judgement: DEC-1, DEC-2, DEC-3, DEC-4, DEC-7, DEC-9 | accepted audit criterion | Hero, cards, sidebar, result sections | Visual comparison at desktop and mobile widths |
| Keep text and controls readable and operable | Modern Web Guidance plus UNSLOP DEC-6, KR-3, KR-3d, KR-10 | accepted audit criterion | Supporting copy, controls, focus and press states | Keyboard smoke check, target-size and contrast inspection |

## Problem

1. **DEC-7 / C-4 — repeated heading scaffolding.** `web/index.html:22,32,51,72,79,114,127,136,150,174` places a tracked uppercase kicker above nearly every heading. The detector reports ten instances, and the rendered page gives these labels more attention than the workflow.
2. **DEC-1, DEC-3, DEC-4, DEC-9 — decoration replaces hierarchy.** `web/style.css:61,102` adds a decorative radial gradient and gives every `.card` a border, radius, translucent fill, and large shadow, including static explanatory sections. The screenshot shows a stack of equally weighted containers instead of a clear query-first workflow.
3. **ST-13 / ST-1 — invented/ad-hoc marks.** `web/index.html:15,38,85` uses an invented letter tile and `?` / `+` glyph tiles without a sourced product icon set.
4. **C-6 / KR-7 — forced display treatment.** `web/index.html:23` forces a line break in the main sentence, while `web/style.css:96` applies `letter-spacing: -.065em`. The detector flags the tracking as crushed.
5. **DEC-6 / J-5 / J-10 — undersized and ad-hoc type.** `web/style.css` contains 15 literal font-size values and sets several explanatory paragraphs to 12–13px. These are hard to read in the desktop screenshot and worse on a phone.
6. **KR-10 / KR-16 — incomplete direct feedback.** Buttons have hover styles but no consistent pressed response.
The detector's 38 DS-2a reports on `:root` token definitions are discarded as false positives: `web/style.css` is the actual token source, so literal values there do not bypass a separate design system.

## Target

- Keep the DOM order, IDs, API endpoints, JavaScript selectors, accessible names, and all application behavior unchanged.
- Remove the hero eyebrow, section kickers, invented brand tile, and decorative question/plus badges. Keep the text wordmark.
- Let the hero heading wrap naturally; use `clamp(2.75rem, 6vw, 4.75rem)`, line-height `1`, normal font tracking, and `text-wrap: balance` as progressive enhancement.
- Add a small semantic type scale in `:root`: `--text-xs: .75rem`, `--text-sm: .875rem`, `--text-base: 1rem`, `--text-lg: 1.125rem`, `--text-xl: 1.375rem`. Use at least `--text-sm` for metadata and `--text-base` for explanatory body copy.
- Remove the page glow and all default card shadows. Keep solid page/surface colors. Static sidebar sections use spacing and one structural separator; the query/upload/result areas may retain a quiet surface because they are interactive or stateful boundaries.
- Remove decorative gradients from the upload and result surfaces. Keep borders only for controls, interactive drop targets, focused/selected states, and boundaries that are necessary to distinguish the workspace.
- Use a `140ms ease-out` direct-feedback transition and `scale: .96` for enabled button presses, disabled under reduced motion.
- Keep desktop targets at least 40px and coarse-pointer targets at least 44px.

## Repository conventions

- Token source: `web/style.css:1-52` (`:root` and light-theme overrides).
- Existing semantic roles: `--bg`, `--surface*`, `--text`, `--muted`, `--subtle`, `--accent*`, `--answer-*`.
- Existing responsive breakpoints: 760px and 520px.
- Existing interaction hooks: all IDs and classes consumed by `web/app.js`; do not rename or remove them unless the class is purely decorative and unused by JavaScript.
- Existing accessibility pattern: native controls, visible `:focus-visible` outlines, labels and descriptions, live status regions, and the skip link.

## Steps

1. Edit `web/index.html` to remove the eyebrow, all `.section-kicker` spans, `.brand-mark`, and `.icon-badge` elements. Remove the forced `<br>` from the H1. Do not change any ID, form, button, link, heading text, or section order.
2. Refactor `web/style.css` at the token source to add the type/motion/target tokens. Replace literal sizes used for UI roles with the new tokens.
3. Replace the global `.card` recipe with a quiet, shadowless section base. Give only interactive/stateful workflow areas a surface; render sidebar cards as unboxed sections separated by spacing and a structural rule. Remove decorative gradients and glows.
4. Tighten the hero/top spacing, preserve a strong query-first hierarchy, and make all body explanations at least 1rem while metadata remains at least .875rem.
5. Add consistent hover/focus/press feedback, `scale: .96` on enabled button presses, 44px coarse-pointer targets, and reduced-motion overrides.
6. Run the full test suite, rerun the unslop detector, and inspect desktop/mobile renders in both themes. Drop detector false positives rather than altering legitimate token definitions or compact metadata.

## Scope bounds

- Do not modify Python/RAG behavior, API endpoints, persistence, evaluation calculations, upload validation, or retrieval copy.
- Do not add a framework, icon library, web font, dependency, analytics, new page, new feature, or invented brand asset.
- Do not delete explanatory content or controls; improve their hierarchy only.
- Do not replace the existing color palette unless contrast fails in a rendered state.
- Do not treat a clean detector exit as visual acceptance.

## Verification

1. **Requirement fidelity:** diff confirms no application ID, action, method, endpoint, download URL, or result container was removed; interact with query, upload selection/removal, evaluation buttons, chunk filters, and download links where safe.
2. **Design-system consumption:** changed sizes, motion, targets, radii, and surfaces resolve through the `:root` roles; inspect computed styles on hero, buttons, query/upload surfaces, sidebar sections, and result surfaces.
3. **Runtime/build checks:** run `pytest -q`; load `/` and confirm no console/runtime error; rerun the detector and adversarially verify every remaining signal.
4. **Visual comparison:** capture 1440×1100 and 390×844 screenshots for both light and dark themes. Confirm query-first hierarchy, natural heading wrap, no unnecessary logo/kicker/icon tiles, no default shadows/glows, readable supporting copy, 8px+ neighboring surface gaps, no clipped controls, and no horizontal page overflow.
5. **Behavioral regression:** use keyboard-only Tab / Shift+Tab / Enter / Space to reach and operate visible controls; confirm focus rings remain visible and state changes do not introduce layout jumps.
6. **Uncovered surface:** independent subagent review is unavailable in this session, so report that limitation rather than claiming owner visual acceptance.

## Execution record

- Changed `web/index.html` and the shared UI roles in `web/style.css`; application IDs, actions, endpoints, and JavaScript behavior remain intact.
- `py -m pytest -q` with third-party plugin autoload disabled: **14 passed**.
- Detector after execution: **38 signals, all DS-2a false positives on the actual token declarations; no confirmed detector finding remains**.
- Visual checks completed at 1440×1100 and 390×844 in light and dark themes; no horizontal page overflow was observed.
- The independent-review requirement remains uncovered because delegation is unavailable in this session.

