"""Scroll-driven Overview illustration with synthetic cells and no API inputs."""

import streamlit as st


_MODULES = ("DEMO_L", "SLQ_L", "PAQ_L", "DR1TOT_L", "BMX_L", "DPQ_L", "HUQ_L", "FNQ_L", "OCQ_L")

# Illustrative rows only. These four examples match 01_clean_codes.py and the
# CDC 2021–2023 DEMO_L, DPQ_L and PAQ_L codebooks, including the specific field.
_FIELDS = ("SEQN", "RIDAGEYR", "DMDMARTZ", "DPQ010", "PAD680", "PAD800")
_EXAMPLES = (
    (101, 77, 77, 2, 360, 30),
    (102, 39, 1, 9, 420, 45),
    (103, 54, 3, None, 240, 20),
    (104, 26, 2, 0, 7777, 60),
    (105, 48, 1, 1, 300, 25),
    (106, 63, 2, 0, 180, 9999),
    (107, 35, 3, 2, 99, 40),
    (108, 58, 1, 1, 270, 77),
)
_FLAGGED = {
    ("DMDMARTZ", 77): "Refused",
    ("DPQ010", 9): "Don’t know",
    ("PAD680", 7777): "Refused",
    ("PAD800", 9999): "Don’t know",
}
# PAQ_L records PAD800 in minutes/session (1–720) and PAD680 in minutes/day
# (0–1380). The short numbers below are measurements in those fields.
_VALID_EXAMPLES = {("RIDAGEYR", 77), ("PAD800", 77), ("PAD680", 99)}

_CSS = """
.nh-story {
    container: cleaning-demo / inline-size;
    color: #0f172a;
    --csv: 0;
    --join: 0;
    --table: 0;
    --check: 0;
    --clean: 0;
}
.nh-story * { box-sizing: border-box; }
.nh-story .nh-panel {
    display: grid;
    grid-template-columns: minmax(14rem, 28fr) minmax(0, 72fr);
    grid-template-rows: minmax(0, 1fr);
    height: var(--available, calc(100dvh - 6.5rem));
    margin-inline: calc(-1 * var(--bleed, 0px));
    gap: clamp(.85rem, 2.5cqi, 3rem);
    padding: clamp(.75rem, min(2.5cqi, 4vh), 2.5rem);
    border: 1px solid #d9e5e9;
    border-radius: 10px;
    background: #f8fafc;
}
.nh-story::after {
    content: ""; display: block;
    height: calc(clamp(62rem, 190svh, 135rem) + var(--intro-hold, 0px));
}
.nh-story .nh-panel { position: sticky; top: var(--pin, 6rem); }
.nh-story .nh-kicker {
    display: flex; align-items: center; justify-content: space-between;
    color: #0f766e; font-size: .75rem; font-weight: 700; letter-spacing: .09em;
    text-transform: uppercase;
}
.nh-story .nh-copy { display: grid; gap: clamp(.7rem, 2.7vh, 1.75rem); min-width: 0; align-self: center; }
.nh-story .nh-steps { display: grid; gap: 1rem; }
.nh-story .nh-step { grid-area: 1 / 1; align-self: center; }
.nh-story .nh-step:not(:first-child) { visibility: hidden; }
.nh-story .nh-step {
    color: #475569; font-size: clamp(.93rem, 1.4cqi, 1.2rem); line-height: 1.5;
    text-wrap: pretty;
}
.nh-story .nh-step strong {
    display: block; margin-bottom: .65rem; font-size: clamp(1.35rem, 2.65cqi, 2.8rem);
    line-height: 1.16; letter-spacing: -.025em; text-wrap: balance; color: #0f172a;
}
.nh-story .nh-step b { font-weight: 650; color: #115e59; }
.nh-story .nh-meter {
    display: block; height: 4px; border-radius: 4px; background: #dbe6ec; overflow: hidden;
}
.nh-story .nh-meter i {
    display: block; height: 100%; background: #0f766e; transform-origin: left; transform: scaleX(.2);
}
.nh-story .nh-note { color: #52647a; font-size: .8rem; line-height: 1.4; }
.nh-story .nh-board {
    container: story-board / size;
    display: grid; grid-template: minmax(0, 1fr) / minmax(0, 1fr);
    place-items: center; min-width: 0; min-height: 0;
    background: radial-gradient(#cfdfe3 .8px, transparent 1px) center / 14px 14px;
}
.nh-story .nh-files, .nh-story .nh-sheet { grid-area: 1 / 1; width: 100%; height: 100%; min-width: 0; min-height: 0; }
.nh-story .nh-files {
    display: grid; grid-template: repeat(3, minmax(0, 1fr)) / repeat(3, minmax(0, 1fr));
    width: 92%; height: 90%; gap: clamp(.4rem, 1.5cqmin, 1rem);
    opacity: calc(1 - var(--join));
}
.nh-story .nh-file {
    position: relative; background: white; border: 1px solid #cbd9e3; border-radius: 9px;
    padding: min(2.4cqb, 1.6cqi) 1.8cqi;
    box-shadow: 0 5px 12px #0f172a0d, 0 1px 2px #0f172a08;
    color: #334155; font-size: clamp(.7rem, min(2.5cqi, 4.2cqb), 1.5rem); font-weight: 650;
    line-height: 1.2;
}
.nh-story .nh-file:first-child { border-color: #459c94; color: #0f766e; z-index: 1; }
.nh-story .nh-base {
    position: absolute; right: 1.8cqi; bottom: 2cqb; padding: .2em .55em;
    border-radius: 4px; background: #115e59; color: white; opacity: var(--base, 0);
    font-size: .8em;
}
.nh-story .nh-file::before {
    content: ""; position: absolute; inset: -1px -1px auto auto;
    width: 3.8cqmin; height: 3.8cqmin; border-bottom-left-radius: 5px;
    background: linear-gradient(45deg, #cbdde3 49%, #f8fafc 51%);
    opacity: calc(1 - var(--csv));
}
.nh-story .nh-lines, .nh-story .nh-cells {
    position: absolute; inset: 32% 1.8cqi 2cqb;
}
.nh-story .nh-lines {
    opacity: calc(1 - var(--csv));
    background: linear-gradient(#8eacbc 0 0) 0 0 / 76% 9%,
                linear-gradient(#c2d2dc 0 0) 0 28% / 95% 9%,
                linear-gradient(#c2d2dc 0 0) 0 56% / 85% 9%,
                linear-gradient(#c2d2dc 0 0) 0 84% / 56% 9%;
    background-repeat: no-repeat;
}
.nh-story .nh-cells {
    opacity: var(--csv); border: 1px solid #9bcac4; border-radius: 3px;
    background: linear-gradient(#9bcac4 1px, transparent 1px) 0 0 / 100% 25%,
                linear-gradient(90deg, #9bcac4 1px, transparent 1px) 0 0 / 33.333% 100%,
                linear-gradient(#b8e5df 25%, transparent 25%),
                linear-gradient(90deg, #e0f5f2 33.33%, white 33.33%);
    transform: scaleY(calc(.75 + .25 * var(--csv)));
}
.nh-story .nh-ext { font-size: .85em; color: #0f766e; opacity: var(--csv); }
.nh-story .nh-cells::before {
    content: "SEQN"; display: grid; place-items: center; width: 33.33%; height: 25%;
    color: #115e59; font-size: min(1.5cqi, 2.75cqb); letter-spacing: .02em;
}
.nh-story .nh-sheet {
    display: grid; grid-template-rows: 1fr 1.6fr repeat(var(--rows), 1fr) 1fr;
    background: white; border-radius: 10px; overflow: hidden;
    border: 1px solid #bdd5d8; box-shadow: 0 6px 18px #0f172a0c;
    opacity: var(--table); transform: scale(calc(.86 + .14 * var(--table)));
    font-variant-numeric: tabular-nums; font-size: clamp(.75rem, min(2.8cqi, 4.3cqb), 1.65rem);
    line-height: 1.15;
}
.nh-story .nh-name {
    display: grid; align-items: center; padding-inline: 2.2cqi; background: #115e59; color: white;
    font-size: .94em; font-weight: 650;
}
.nh-story .nh-name span, .nh-story .nh-foot > div {
    grid-area: 1 / 1; display: flex; align-items: center; height: 100%;
    line-height: 1; white-space: nowrap;
}
.nh-story .nh-name span { transform-origin: left center; }
.nh-story .nh-name span:last-child, .nh-story .nh-na,
.nh-story .nh-foot > div:not(:first-child) { opacity: 0; }
.nh-story .nh-row {
    display: grid; grid-template-columns: .85fr .72fr 1.18fr 1fr 1.08fr 1.15fr;
    align-items: stretch; text-align: center; border-top: 1px solid #e2e8f0;
}
.nh-story .nh-row > span {
    display: grid; place-items: center; align-content: center; min-width: 0;
    border-left: 1px solid #e2e8f0;
}
.nh-story .nh-row > span:first-child {
    border-left: none; background: #effaf8; color: #115e59; font-weight: 650;
}
.nh-story .nh-fields { color: #334155; background: #f1f5f9; font-size: .81em; font-weight: 650; }
.nh-story .nh-fields small { color: #52647a; font-size: .84em; font-weight: 500; margin-top: .2em; }
.nh-story .nh-keep { background: rgb(204 251 241 / var(--check)); }
.nh-story .nh-special {
    position: relative;
    background: linear-gradient(rgb(241 245 249 / var(--clean)) 0 0), rgb(254 235 191 / var(--check));
}
.nh-story .nh-special > * {
    position: absolute; inset: 0; width: 100%; height: 100%; display: grid; place-items: center;
    font-size: min(1em, 4.3cqb); line-height: 1;
}
/* Reserve space gradually for the response label without reflowing the row. */
.nh-story .nh-code { translate: 0 calc(-18% * var(--label-space, 0)); }
.nh-story .nh-reason {
    font-size: .64em; color: #854d0e; font-weight: 600;
    opacity: var(--reason, 0); transform: translateY(calc(34% - 7% * var(--reason, 0)));
}
.nh-story .nh-na { color: #52647a; font-style: italic; }
.nh-story .nh-foot {
    display: grid; place-items: center; padding-inline: .4rem; text-align: center;
    color: #475569; font-size: .85em; border-top: 1px solid #e2e8f0;
}
.nh-story .nh-foot > div:last-child { color: #115e59; font-weight: 650; }
.nh-story .nh-legend { gap: 1rem; }
.nh-story .nh-legend span { display: inline-flex; gap: .4rem; align-items: center; }
.nh-story .nh-legend span::before {
    content: ""; width: .55rem; height: .55rem; border-radius: 50%; background: #0f766e;
}
.nh-story .nh-legend span:last-child::before { background: #da8718; }
@container cleaning-demo (max-width: 51rem) {
    .nh-story .nh-panel {
        grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(13rem, 1fr);
        gap: 1rem; padding: clamp(.5rem, 2.3cqi, 1rem);
    }
    .nh-story .nh-copy { gap: .5rem; }
    .nh-story .nh-step { line-height: 1.35; }
    .nh-story .nh-step strong { margin-bottom: .3rem; }
}
@container story-board (max-width: 34rem) {
    .nh-story .nh-fields small, .nh-story .nh-reason, .nh-story .nh-cells::before { display: none; }
    .nh-story .nh-code { translate: none; }
    .nh-story .nh-file { padding: 1.5cqb 1cqi; font-size: clamp(.64rem, 3cqi, .9rem); }
    .nh-story .nh-ext { display: none; }
    .nh-story .nh-fields { font-size: clamp(.58rem, 2.9cqi, .85rem); }
    .nh-story .nh-legend { gap: .5rem; }
}
@container story-board (max-height: 24rem) {
    .nh-story .nh-reason, .nh-story .nh-cells::before { display: none; }
    .nh-story .nh-code { translate: none; }
}
@container story-board (max-height: 19rem) {
    .nh-story .nh-fields small { display: none; }
    .nh-story .nh-file { padding-block: 1cqb; }
    .nh-story .nh-lines, .nh-story .nh-cells { top: 38%; }
}
@container cleaning-demo (max-width: 26rem) {
    .nh-story .nh-panel { gap: .65rem; }
    .nh-story .nh-step { font-size: .87rem; }
    .nh-story .nh-legend { gap: .6rem; }
}
@media (max-height: 640px) {
    .nh-story .nh-panel { padding-block: .5rem; gap: .65rem; }
    .nh-story .nh-copy { gap: .35rem; }
    .nh-story .nh-step { font-size: .85rem; line-height: 1.3; }
    .nh-story .nh-step strong { font-size: 1.15rem; margin-bottom: .25rem; }
    @container cleaning-demo (min-width: 33rem) {
        .nh-story .nh-panel { grid-template: minmax(0, 1fr) / minmax(12rem, 29fr) minmax(0, 71fr); }
    }
}
"""

_HTML = """
<div class="nh-story" role="region" aria-label="How NHANES files become a clean table">
  <div class="nh-panel">
    <div class="nh-copy">
      <div class="nh-kicker">Cleaning demo <span class="nh-count" aria-hidden="true">01 / 05</span></div>
      <div class="nh-meter" aria-hidden="true"><i></i></div>
      <div class="nh-steps">
        <div class="nh-step"><strong>Nine source files</strong>
          NHANES publishes each module as a SAS transport file (.xpt). Each file uses <b>SEQN</b> to identify participants.</div>
        <div class="nh-step"><strong>Standardize the files</strong>
          Decode text, restore SAS zeros and check that each ID is unique within its module. The nine grids illustrate the tables in CSV form.</div>
        <div class="nh-step"><strong>One row per participant</strong>
          Start with <b>DEMO_L</b>. Left join the other eight modules one-to-one on <b>SEQN</b>. Everyone stays on the roster, even without a match.</div>
        <div class="nh-step"><strong>Special Codes in Dataset</strong>
          Multiple 7/9 might means NaN in some columns. It depends on the variable. Rather than blindly stripping 77/99 everywhere, codebook rules keep valid values (for example, 77 years old is valid in age) and recode only true nonresponse codes.</div>
        <div class="nh-step"><strong>A clean foundation</strong>
          We applied variable-specific codebook rules to recode non-informative responses as missing. Valid values and all rows were retained; no values were imputed at this stage.</div>
      </div>
      <div class="nh-note">Illustrative data<span class="nh-hint" aria-hidden="true"> · Scroll to explore ↓</span></div>
    </div>
    <div class="nh-board" aria-hidden="true">
      <div class="nh-files">{files}</div>
      <div class="nh-sheet" style="--rows: {n_rows}">
        <div class="nh-name"><span>nhanes_tidy.csv</span><span>nhanes_clean.csv</span></div>
        <div class="nh-row nh-fields">
          <span>SEQN<small>Person ID</small></span><span>Age<small>Years</small></span>
          <span>Marital status<small>DMDMARTZ</small></span><span>DPQ010<small>Low interest</small></span>
          <span>PAD680<small>Sitting<br>min/day</small></span><span>PAD800<small>Moderate PA<br>min/session</small></span>
        </div>
        {rows}
        <div class="nh-foot">
          <div>SEQN links records across modules</div>
          <div class="nh-legend"><span>Valid values</span><span>Nonresponse codes</span></div>
          <div>Example: {n_rows} rows kept, {n_recoded} cells recoded</div>
        </div>
      </div>
    </div>
  </div>
</div>

"""

_JS = """
export default function({parentElement}) {
    const root = parentElement.querySelector(".nh-story");
    root.disposeStory?.();
    const panel = root.querySelector(".nh-panel");
    const steps = [...root.querySelectorAll(".nh-step")];
    const meter = root.querySelector(".nh-meter i");
    const count = root.querySelector(".nh-count");
    const tiles = [...root.querySelectorAll(".nh-file")];
    const before = root.querySelectorAll(".nh-name span:first-child, .nh-code");
    const after = root.querySelectorAll(".nh-name span:last-child, .nh-na");
    const [joinNote, legend, summary] = root.querySelectorAll(".nh-foot > div");
    const main = root.closest(".stMain, [data-testid='stMain'], main");
    const nav = main?.querySelector(".st-key-section_nav");
    // Offsets in fractions of a tile, then tilt in degrees. Fixed poses make
    // reverse scrolling retrace the same path, even after a Streamlit rerun.
    const poses = [
        [-.10,  .07, -10], [ .04, -.14,   6], [ .12,  .02,  11],
        [ .06, -.04,   7], [-.09,  .10, -11], [ .01, -.09,  -6],
        [-.13,  .10,  -6], [ .11, -.03,   9], [ .08,  .13,  -8]
    ];

    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const clamp = x => Math.max(0, Math.min(1, x));
    const ease = x => x * x * (3 - 2 * x);
    let frame = 0, pin = 0, distance = 0, previous = null, correction = 0;
    let introHold = 0;
    let offsets = [];

    function paint() {
        frame = 0;
        if (distance <= introHold) return;
        const top = root.getBoundingClientRect().top;
        const progress = clamp((pin - top) / distance);
        // Sticky normally handles this entirely. If a Streamlit wrapper clips overflow
        // and becomes the sticky containing scrollport, compensate within the same track.
        const deltaY = top + progress * distance - panel.getBoundingClientRect().top;
        if (Math.abs(deltaY) > .5) {
            correction += deltaY;
            panel.style.transform = `translateY(${correction}px)`;
        }
        if (progress === previous) return;
        previous = progress;
        // Only the opening documents get extra space. The original track
        // then maps directly to all four transitions in either direction.
        const travel = clamp((pin - top - introHold) / (distance - introHold));
        const position = travel * (steps.length - 1);
        render(motion.matches ? Math.round(position) : position);
    }

    // Keep one layer fully legible. Move the old text up before revealing the
    // new text below it, then center the new text once the old layer is gone.
    function exchange(progress) {
        return {
            lift: ease(clamp(progress / .30)),
            enter: ease(clamp((progress - .30) / .20)),
            leave: 1 - ease(clamp((progress - .50) / .20)),
            lower: 1 - ease(clamp((progress - .70) / .30)),
        };
    }

    function place(element, lane, opacity) {
        element.style.opacity = opacity;
        element.style.transform = `translateY(${lane * 25}%) scale(${1 - .16 * Math.abs(lane)})`;
    }

    function render(scene) {
        const index = Math.round(scene);
        const ramp = (from, to) => ease(clamp((scene - from) / (to - from)));
        const loose = 1 - ramp(.06, .92);
        const join = ramp(1.24, 1.92);
        const check = ramp(2.25, 2.8);
        const clean = ramp(3.25, 3.84);
        root.style.setProperty("--csv", ramp(.16, .82));
        root.style.setProperty("--base", ramp(.75, 1));
        root.style.setProperty("--join", ramp(1.65, 1.94));
        root.style.setProperty("--table", ramp(1.68, 1.98));
        root.style.setProperty("--check", check);
        root.style.setProperty("--clean", clean);
        const mark = exchange(clamp((scene - 2.25) / .55));
        const swap = exchange(clamp((scene - 3.25) / .59));
        root.style.setProperty("--label-space", check * (1 - swap.lift));
        root.style.setProperty("--reason", ramp(2.57, 2.80) * (1 - swap.lift));
        before.forEach(element => place(element, -swap.lift, swap.leave));
        after.forEach(element => place(element, swap.lower, swap.enter));
        place(joinNote, -mark.lift, mark.leave);
        place(legend, mark.lower - swap.lift, mark.enter * swap.leave);
        place(summary, swap.lower, swap.enter);
        tiles.forEach((tile, i) => {
            const [x, y, dx, dy, tilt] = offsets[i];
            const scale = 1 - .14 * loose - .46 * join;
            tile.style.transform = `translate(${dx * loose + x * join}px, ${dy * loose + y * join}px)
                rotate(${tilt * loose}deg) scale(${scale})`;
        });
        steps.forEach((step, i) => {
            step.style.visibility = i === index ? "visible" : "hidden";
            if (i !== index) return;
            const delta = i - scene;
            step.style.opacity = 1 - .45 * ease(clamp((Math.abs(delta) - .35) / .15));
            step.style.transform = `translateY(${Math.max(-1, Math.min(1, delta)) * 12}px)`;
        });
        const label = `0${index + 1} / 0${steps.length}`;
        if (count.textContent !== label) count.textContent = label;
        meter.style.transform = `scaleX(${(scene + 1) / steps.length})`;
    }

    function schedule() {
        if (!frame) frame = requestAnimationFrame(paint);
    }

    function layout() {
        // Use the visible dashboard area below the existing sticky navigation.
        // Leave the sidebar and the document's own scroll position untouched.
        const bounds = root.getBoundingClientRect();
        const area = main?.getBoundingClientRect();
        const gutter = area ? Math.min(bounds.left - area.left, area.right - bounds.right) : 0;
        const bleed = Math.max(0, Math.min(80, gutter - 16));
        pin = Math.max(88, (nav?.offsetHeight || 0) + 34);
        introHold = Math.round(Math.min(180, Math.max(80, window.innerHeight * .16)));
        root.style.setProperty("--intro-hold", introHold + "px");
        root.style.setProperty("--available", Math.max(240, window.innerHeight - pin - 12) + "px");
        root.style.setProperty("--bleed", bleed + "px");
        root.style.setProperty("--pin", pin + "px");
        const height = panel.getBoundingClientRect().height;
        distance = Math.max(0, root.getBoundingClientRect().height - height);
        const middle = tiles[4];
        const width = middle.offsetWidth;
        const depth = middle.offsetHeight;
        // Limit rotation on unusually tall or wide viewports to keep the corners inside.
        const tiltLimit = clamp(1.45 * Math.min(width, depth) / Math.max(1, width, depth));
        offsets = tiles.map((tile, i) => {
            const [dx, dy, tilt] = poses[i];
            return [middle.offsetLeft - tile.offsetLeft, middle.offsetTop - tile.offsetTop,
                    width * dx, depth * dy, tilt * tiltLimit];
        });
        previous = null;
        schedule();
    }

    const observer = new ResizeObserver(layout);
    observer.observe(root);
    observer.observe(panel);
    if (nav) observer.observe(nav);
    // Scroll events do not bubble. Capture both Streamlit's nested scrolling and
    // document scrolling without handling wheel, touch, keyboard or anchor events.
    window.addEventListener("scroll", schedule, {passive: true, capture: true});
    window.addEventListener("resize", layout);
    motion.addEventListener("change", layout);
    layout();
    root.disposeStory = () => {
        observer.disconnect();
        cancelAnimationFrame(frame);
        window.removeEventListener("scroll", schedule, true);
        window.removeEventListener("resize", layout);
        motion.removeEventListener("change", layout);
        panel.style.removeProperty("transform");
    };
    return root.disposeStory;
}
"""


def _example_table():
    rows = []
    recoded = 0
    for values in _EXAMPLES:
        cells = []
        for field, value in zip(_FIELDS, values, strict=True):
            reason = _FLAGGED.get((field, value))
            if reason:
                recoded += 1
                cells.append(
                    f'<span class="nh-special"><span class="nh-code">{value}</span>'
                    f'<small class="nh-reason">{reason}</small><span class="nh-na">NaN</span></span>'
                )
            elif (field, value) in _VALID_EXAMPLES:
                cells.append(f'<span class="nh-keep">{value}</span>')
            else:
                cells.append(f'<span>{value if value is not None else ""}</span>')
        rows.append('<div class="nh-row">' + "".join(cells) + "</div>")
    return "".join(rows), recoded


def cleaning_story():
    """Render the first scene immediately, then let the component scrub it locally."""
    files = "".join(
        f'<div class="nh-file">{name}<span class="nh-ext">.csv</span>'
        '<div class="nh-lines"></div><div class="nh-cells"></div>'
        + ('<div class="nh-base">Base</div>' if name == "DEMO_L" else "")
        + "</div>"
        for name in _MODULES
    )
    rows, recoded = _example_table()
    html = _HTML.format(files=files, rows=rows, n_rows=len(_EXAMPLES), n_recoded=recoded)
    story = st.components.v2.component(
        "nhanes_cleaning_story", html=html, css=_CSS, js=_JS, isolate_styles=False
    )
    story(key="overview_cleaning_story")
