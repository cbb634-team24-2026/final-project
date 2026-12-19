"""Local cover artwork and scroll-linked introduction for the dashboard."""

from base64 import b64encode
from pathlib import Path

import streamlit as st


# Embed the static artwork once on module import. No remote image host or
# Streamlit static-file server is required. See README.md for its provenance.
_PHOTO = Path(__file__).with_name("assets") / "lakeside-run.jpg"
_HTML = """
<div class="nh-opening">
  <div class="nh-cover">
    <img class="nh-landscape" src="data:image/jpeg;base64,PHOTO_DATA" alt="" fetchpriority="high">
    <div class="nh-cover-copy">
      <div class="nh-cover-title">
        <h1 aria-label="NHANES | Lifestyle &amp; Health">NHANES<span class="nh-subtitle"><span class="nh-divider">|</span> Lifestyle &amp; Health</span></h1>
        <div class="nh-byline"><strong>Team 24</strong><span>Liam Lian &amp; Tailei Liu</span></div>
      </div>
      <div class="nh-question">How do daily habits<br>relate to health?</div>
    </div>
    <a class="nh-explore" href="#overview" target="_self" aria-label="Go to Overview">
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"
           stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M12 4v16m-6-6 6 6 6-6"/>
      </svg>
      Scroll to explore
    </a>
  </div>
</div>
""".replace("PHOTO_DATA", b64encode(_PHOTO.read_bytes()).decode("ascii"))


_CSS = """
/* Only the cover extends behind Streamlit's header and the leading block gap. */
.stApp:has(.nh-opening[data-at-top]) [data-testid="stHeader"] { background: transparent; }
.nh-opening {
    margin-top: -2.5rem;
    --edge: 0px;
    --reveal: 0;
    --travel: 0;
    --title: 1;
    --question: 0;
    --cue: 1;
}
.nh-opening::after { content: ""; display: block; height: 52svh; }
.nh-opening .nh-cover {
    position: sticky; top: 0;
    margin-inline: calc(-1 * var(--edge));
    height: 100svh; min-height: 19rem;
    isolation: isolate; overflow: hidden; container: nh-cover / inline-size;
    background: #06232c; color: white;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    clip-path: inset(0 calc(var(--reveal) * var(--edge)) round calc(var(--reveal) * 14px));
}
.nh-opening .nh-landscape, .nh-opening .nh-cover::before {
    position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none;
}
.nh-opening .nh-landscape {
    object-fit: cover; object-position: 76% 61%; z-index: -2;
    transform-origin: 76% 58%; transform: scale(calc(1 + var(--travel) * .115));
}
.nh-opening .nh-cover::before {
    content: ""; z-index: -1;
    background: linear-gradient(90deg, #03191f91, #03191f59 44%, transparent 76%),
                linear-gradient(0deg, #02181fc9, transparent 32%);
}
.nh-opening .nh-cover-copy {
    position: absolute; inset: 0 0 4% 10%; display: grid; align-items: center;
    pointer-events: none; color: #fff; text-shadow: 0 2px 24px #03191f36;
}
.nh-opening .nh-cover-title, .nh-opening .nh-question { grid-area: 1 / 1; }
.nh-opening .nh-cover-title {
    opacity: var(--title); transform-origin: left center;
    transform: translateY(calc((var(--title) - 1) * 2.8rem)) scale(calc(.94 + var(--title) * .06));
}
.nh-opening .nh-byline strong {
    font-size: clamp(.72rem, 1.05cqi, 1rem); line-height: 1.4;
    font-weight: 650; letter-spacing: .14em; text-transform: uppercase; color: #a6f4e4;
}
.nh-opening .nh-cover h1 {
    font: inherit; color: #fff !important; margin: 0 !important; padding: 0 !important;
    font-size: min(10.6cqi, 18svh) !important; font-weight: 750 !important;
    line-height: .95; letter-spacing: -.065em; white-space: nowrap;
}
.nh-opening .nh-subtitle {
    display: flex; align-items: center; font-size: .4375em;
    font-weight: 450; line-height: 1.12; letter-spacing: -.045em; margin-top: .24em;
}
.nh-opening .nh-divider {
    background: #5eead4; width: .057em; height: .84em; margin-right: .36em;
    color: transparent; overflow: hidden; text-shadow: none;
}
.nh-opening .nh-byline {
    display: flex; align-items: center; gap: .95em; margin-top: min(5vh, 3rem);
    font-size: clamp(.9rem, 1.43cqi, 1.4rem); font-weight: 450; color: #f2f9f9;
}
.nh-opening .nh-byline span { border-left: 1px solid #ffffff75; padding-left: .95em; line-height: 1.15; }
.nh-opening .nh-question {
    opacity: var(--question); transform: translateY(calc((1 - var(--question)) * 2.8rem));
    font-size: min(5.6cqi, 10svh); font-weight: 640; letter-spacing: -.052em; line-height: 1.05;
}
.nh-opening .nh-explore {
    position: absolute; left: 10%; bottom: 6%; display: inline-flex; align-items: center;
    gap: .7rem; padding: .4rem 0; opacity: var(--cue); color: white;
    text-decoration: none; font-weight: 500; font-size: .9rem; letter-spacing: .015em;
}
.nh-opening .nh-explore svg {
    box-sizing: content-box; padding: .42rem; border: 1px solid #ffffff80; border-radius: 50%;
}
.nh-opening .nh-explore:hover, .nh-opening .nh-explore:focus-visible { color: #a6f4e4; }
.nh-opening .nh-explore:focus-visible { opacity: 1; outline: 2px solid currentColor; outline-offset: 4px; }
@container nh-cover (max-width: 44rem) {
    .nh-opening .nh-cover-copy { left: 8%; }
    .nh-opening .nh-explore { left: 8%; }
    .nh-opening .nh-byline { font-size: clamp(.78rem, 3.4cqi, 1rem); gap: .75em; }
    .nh-opening .nh-byline strong { font-size: clamp(.6rem, 2.5cqi, .72rem); }
}
@media (orientation: portrait) {
    .nh-opening .nh-cover::before {
        background: linear-gradient(180deg, #03191fd9, #03191f88 30%, transparent 55%, #03191f0d 74%, #03191fcc);
    }
    .nh-opening .nh-cover-copy { inset-block: 4% 60%; }
    .nh-opening .nh-cover h1 { font-size: min(16.5cqi, 11svh) !important; }
    .nh-opening .nh-question { font-size: min(8.9cqi, 8svh); }
    .nh-opening .nh-byline { margin-top: 2.6vh; }
}
@media (max-height: 32rem) {
    .nh-opening .nh-explore { bottom: 2%; font-size: .78rem; }
    .nh-opening .nh-explore svg { padding: .2rem; }
    .nh-opening .nh-byline { margin-top: 3vh; }
}
@media (prefers-reduced-motion: reduce) {
    .nh-opening::after { height: 0; }
    .nh-opening .nh-cover { position: relative; top: 0; clip-path: none; }
    .nh-opening .nh-landscape, .nh-opening .nh-cover-title { transform: none; }
    .nh-opening .nh-cover-title, .nh-opening .nh-explore { opacity: 1; }
    .nh-opening .nh-question { display: none; }
}
"""


_JS = """
export default function({parentElement}) {
    const track = parentElement.querySelector(".nh-opening");
    track.disposeOpening?.();
    const cover = track.querySelector(".nh-cover");
    const cue = track.querySelector(".nh-explore");
    const main = track.closest(".stMain, [data-testid='stMain'], main");
    // A matching URL fragment makes Streamlit scroll when it mounts the heading.
    // Consume only incoming section links, once per document (not on reruns).
    const page = document.documentElement;
    if (!page.hasAttribute("data-nh-opening-initialized")) {
        page.setAttribute("data-nh-opening-initialized", "");
        if (/^#(overview|analysis-[123])$/.test(location.hash)) {
            history.replaceState(history.state, "", location.pathname + location.search);
        }
        if (!location.hash) main?.scrollTo({top: 0, behavior: "instant"});
    }
    let frame = 0, previous = -1, start = 0, distance = 0;
    const clamp = x => Math.max(0, Math.min(1, x));
    const smooth = x => x * x * (3 - 2 * x);

    function paint() {
        frame = 0;
        const {top, bottom} = track.getBoundingClientRect();
        track.toggleAttribute("data-at-top", bottom > 24);
        const progress = distance > 0 ? clamp((start - top) / distance) : 0;
        if (progress === previous) return;
        previous = progress;
        const ramp = (a, b) => smooth(clamp((progress - a) / (b - a)));
        track.style.setProperty("--travel", smooth(progress));
        track.style.setProperty("--reveal", ramp(.26, 1));
        track.style.setProperty("--title", 1 - ramp(.08, .54));
        track.style.setProperty("--question", ramp(.54, .94));
        const hint = 1 - ramp(0, .32);
        track.style.setProperty("--cue", hint);
        cue.style.pointerEvents = hint ? "auto" : "none";
        cue.tabIndex = hint ? 0 : -1;
    }

    function schedule() {
        if (!frame) frame = requestAnimationFrame(paint);
    }

    function layout() {
        const box = track.getBoundingClientRect();
        const area = main?.getBoundingClientRect();
        const edge = area ? Math.max(0, Math.min(box.left - area.left, area.right - box.right)) : 0;
        track.style.setProperty("--edge", edge + "px");
        start = parseFloat(getComputedStyle(cover).top) || 0;
        distance = Math.max(0, box.height - cover.getBoundingClientRect().height);
        previous = -1;
        schedule();
    }

    const observer = new ResizeObserver(layout);
    observer.observe(track);
    if (main) observer.observe(main);
    window.addEventListener("scroll", schedule, {passive: true, capture: true});
    layout();
    track.disposeOpening = () => {
        observer.disconnect();
        cancelAnimationFrame(frame);
        window.removeEventListener("scroll", schedule, true);
    };
    return track.disposeOpening;
}
"""


def dashboard_opening():
    cover = st.components.v2.component(
        "nhanes_opening", html=_HTML, css=_CSS, js=_JS, isolate_styles=False
    )
    cover(key="dashboard_opening")
