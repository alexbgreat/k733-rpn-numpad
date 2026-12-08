#!/usr/bin/env python
"""Generate docs/segment-map.html from analysis/segment_map.json."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PAGE = r'''<title>K733 Segment Map</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;600&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
/* Layout: one column; the display glass is the hero, byte strip + inspector beside/below it, full bit table after. */
:root{
  --bg:#f3f4f8; --surface:#ffffff; --fg:#1b1d2a; --muted:#5d6077; --line:#d9dbe6; --accent:#4b45c9; --on-accent:#ffffff;
  --glass:#0b0c17; --glass-hi:#15172a; --glass-edge:#23253a; --seg-off:#1b1d2e; --seg-on:#e9e6ff; --glow:rgba(170,160,255,.55);
  --g-digit:#7c86b8; --g-separator:#e0a62a; --g-battery:#3fae94; --g-mode:#d96a9a; --g-link:#4f9fe0; --g-annunciator:#b57ee6;
  --f-display:"Chakra Petch", "Segoe UI", system-ui, sans-serif;
  --f-body:"IBM Plex Sans", "Segoe UI", system-ui, sans-serif;
  --f-mono:"IBM Plex Mono", ui-monospace, Consolas, monospace;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){
  --bg:#10111a; --surface:#181a26; --fg:#e6e7f2; --muted:#9a9db5; --line:#2a2d40; --accent:#9d97ff; --on-accent:#10111a; color-scheme:dark}}
:root[data-theme="dark"]{--bg:#10111a; --surface:#181a26; --fg:#e6e7f2; --muted:#9a9db5; --line:#2a2d40; --accent:#9d97ff; --on-accent:#10111a; color-scheme:dark}
body{background:var(--bg);color:var(--fg);font-family:var(--f-body);font-size:15px;line-height:1.55}
.wrap{max-width:1080px;margin:0 auto;padding-block:28px 56px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:grid;gap:28px}
header{display:grid;gap:6px}
h1{font-family:var(--f-display);font-weight:600;font-size:clamp(1.7rem,4vw,2.4rem);letter-spacing:.01em;margin:0;text-wrap:balance}
h2{font-family:var(--f-display);font-weight:600;font-size:1.2rem;margin:0 0 10px;letter-spacing:.02em}
.lede{color:var(--muted);max-width:68ch;margin:0}
.mono{font-family:var(--f-mono);font-variant-numeric:tabular-nums}
.glass{background:radial-gradient(120% 140% at 50% 0%,var(--glass-hi) 0%,var(--glass) 70%);border:1px solid var(--glass-edge);border-radius:14px;padding:18px}
.glass svg{display:block;width:100%;height:auto}
.glass{max-width:520px;margin-inline:auto;padding:10px 12px}
.wrap>section:first-of-type{position:sticky;top:0;z-index:5;background:var(--bg);padding-block:8px;margin-block:-8px;border-bottom:1px solid var(--line)}
.wrap>section:first-of-type .toolbar{margin-top:8px}
.toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;margin-top:12px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
button{font:inherit;cursor:pointer}
.chip{font-family:var(--f-mono);font-size:12.5px;border:1px solid var(--line);background:var(--surface);color:var(--fg);border-radius:999px;padding:4px 10px;display:inline-flex;align-items:center;gap:6px}
.chip[aria-pressed="true"]{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent) inset}
.chip:focus-visible,.byte:focus-visible,td button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.dot{width:9px;height:9px;border-radius:50%;display:inline-block;flex:none}
.seg{fill:var(--seg-off);transition:fill .15s,opacity .15s;cursor:pointer}
.segtext{fill:var(--seg-off);font-family:var(--f-display);font-weight:600;cursor:pointer;transition:fill .15s,opacity .15s}
.on .seg,.on .segtext{fill:var(--seg-on);filter:drop-shadow(0 0 3px var(--glow))}
.hot .seg,.hot .segtext{fill:var(--hot)!important;filter:drop-shadow(0 0 6px var(--hot))}
.photo{opacity:0;transition:opacity .2s}
.showphoto .photo{opacity:.9}
.showphoto .seg,.showphoto .segtext{opacity:0}
.showphoto .hot .seg,.showphoto .hot .segtext{opacity:.85}
.panel{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,330px);gap:20px}
@media (max-width:760px){.panel{grid-template-columns:1fr}}
.card{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:16px;min-width:0}
.bytes{display:grid;grid-template-columns:repeat(13,minmax(0,1fr));gap:4px}
@media (max-width:620px){.bytes{grid-template-columns:repeat(7,minmax(0,1fr))}}
.byte{font-family:var(--f-mono);font-size:12px;border:1px solid var(--line);background:var(--bg);color:var(--fg);border-radius:8px;padding:6px 0;text-align:center}
.byte small{display:block;color:var(--muted);font-size:10.5px}
.byte[aria-pressed="true"]{background:var(--accent);color:var(--on-accent);border-color:var(--accent)}
.byte[aria-pressed="true"] small{color:inherit;opacity:.85}
.insp dl{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;margin:0}
.insp dt{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.06em;padding-top:2px}
.insp dd{margin:0;min-width:0;overflow-wrap:anywhere}
.insp .name{font-family:var(--f-display);font-size:1.35rem;font-weight:600;margin:0 0 10px;display:flex;align-items:center;gap:8px}
.hint{color:var(--muted);font-size:13.5px;margin:10px 0 0}
.tablewrap{overflow-x:auto}
table{border-collapse:separate;border-spacing:3px;width:100%;min-width:780px}
th{font-family:var(--f-mono);font-weight:500;font-size:12px;color:var(--muted);text-align:left;padding:4px 6px;vertical-align:bottom}
td{padding:0}
td button{width:100%;text-align:left;border:1px solid var(--line);border-left:4px solid var(--c);background:var(--surface);color:var(--fg);border-radius:6px;padding:6px 7px;font-size:12.5px;line-height:1.25}
td button:hover,td button.sel{background:color-mix(in srgb,var(--c) 20%,var(--surface))}
td.src{font-family:var(--f-mono);font-size:11.5px;color:var(--muted);padding:0 8px;white-space:nowrap}
.notes{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:20px}
.notes p{margin:0;color:var(--muted);font-size:14px}
.notes h3{font-family:var(--f-display);font-size:1rem;margin:0 0 4px;color:var(--fg)}
code{font-family:var(--f-mono);font-size:.92em}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style>
<div class="wrap">
<header>
  <a href="./" style="color:var(--muted);text-decoration:none;font-size:14px">&larr; K733 RPN Numpad</a>
  <h1>K733 Segment Map</h1>
  <p class="lede">Which bit of the firmware's 13-byte display buffer drives each mark on the K733 COVE calculator glass, mapped on hardware from a calibration video. Hover or tap a segment to see what controls it.</p>
</header>

<section>
  <div class="glass" id="glass"><svg id="disp" viewBox="0 0 820 215" role="img" aria-label="Schematic of the calculator display"></svg></div>
  <div class="toolbar">
    <div class="chips" id="groups" aria-label="Light one group"></div>
    <div class="chips">
      <button class="chip" id="photoBtn" aria-pressed="false">Show photo</button>
      <button class="chip" id="allBtn" aria-pressed="false">Light all</button>
    </div>
  </div>
</section>

<section class="panel">
  <div class="card">
    <h2>Wire buffer</h2>
    <p class="hint" style="margin:0 0 10px">The firmware sends these 13 bytes to the driver chip on every refresh, from <code>0x846CE4</code> up. Pick a byte to light its eight bits.</p>
    <div class="bytes" id="bytes"></div>
  </div>
  <div class="card insp" id="insp" aria-live="polite"></div>
</section>

<section>
  <h2>Every bit</h2>
  <div class="tablewrap"><table id="tbl"></table></div>
</section>

<section class="notes">
  <div><h3>How it was mapped</h3><p>A patch played a sequence on the glass: sync flashes, then frames lighting the bits whose index is r mod 3, then mod 5, then mod 7. Each mark lights once per group, and its three frame numbers give the bit by the Chinese remainder theorem (3&times;5&times;7 = 105 &ge; 104). The hand-held video was aligned frame by frame on the backlit keycaps.</p></div>
  <div><h3>Separators for RPN</h3><p>The seven apostrophes sit between digits 1|2 through 7|8, and the stock firmware never lights them. RPN mode will use them as the stack-depth gauge: sep 1&ndash;2 are <code>wire[12]</code> bits 6&ndash;7, sep 3&ndash;7 are <code>wire[0]</code> bits 0&ndash;4.</p></div>
  <div><h3>Still open</h3><p>Five bits draw the battery outline together (<code>wire[0].7</code> and <code>wire[1].4&ndash;7</code>), each lighting part of the frame. The video could not cleanly separate which bit draws which edge, so they share one outline here.</p></div>
</section>
</div>

<script>
const DATA = __DATA__;
const GROUPS = {digit:"Digits",separator:"Separators",battery:"Battery",mode:"PC / CAL",link:"Link icons",annunciator:"G / − / E"};
const hex = n => "0x" + n.toString(16).toUpperCase();
const SRC = ["0x846D3C", "0x846D3D"].concat(Array.from({length:10}, (_, i) => "shadow " + hex(0x847034 + i))).concat(["0x84703E | 0x846D3F"]);
const NS = "http://www.w3.org/2000/svg";
const svg = document.getElementById("disp");
const gcol = g => getComputedStyle(document.documentElement).getPropertyValue("--g-" + g).trim();
const byBit = {}; DATA.bits.forEach(b => byBit[b.bit] = b);

const img = document.createElementNS(NS, "image");
img.setAttribute("href", DATA.image); img.setAttribute("width", 820); img.setAttribute("height", 215); img.setAttribute("class", "photo");
svg.appendChild(img);

const nodes = {};
const TEXTUAL = new Set(["mode", "link", "annunciator"]);
DATA.bits.forEach(b => {
  const g = document.createElementNS(NS, "g");
  const sh = b.shapes;
  if (TEXTUAL.has(b.group)) {
    const x0 = Math.min(...sh.map(s => s[0])), y0 = Math.min(...sh.map(s => s[1]));
    const x1 = Math.max(...sh.map(s => s[0] + s[2])), y1 = Math.max(...sh.map(s => s[1] + s[3]));
    const label = b.name.replace(" (minus)", "");
    const t = document.createElementNS(NS, "text");
    t.textContent = label; t.setAttribute("class", "segtext");
    t.setAttribute("x", (x0 + x1) / 2); t.setAttribute("y", y1);
    t.setAttribute("text-anchor", "middle");
    t.setAttribute("font-size", Math.max(16, (y1 - y0) * 1.2));
    if (label.length > 1) { t.setAttribute("textLength", x1 - x0 + 2); t.setAttribute("lengthAdjust", "spacingAndGlyphs"); }
    g.appendChild(t);
  } else {
    sh.forEach(s => {
      let el;
      if (b.name.endsWith(" dp")) {
        el = document.createElementNS(NS, "circle");
        el.setAttribute("cx", s[0] + s[2] / 2); el.setAttribute("cy", s[1] + s[3] / 2); el.setAttribute("r", Math.max(s[2], s[3]) / 2 + 0.5);
      } else {
        el = document.createElementNS(NS, "rect");
        el.setAttribute("x", s[0]); el.setAttribute("y", s[1]); el.setAttribute("width", s[2]); el.setAttribute("height", s[3]);
        el.setAttribute("rx", Math.min(s[2], s[3]) / 2.2);
      }
      el.setAttribute("class", "seg"); g.appendChild(el);
    });
  }
  const title = document.createElementNS(NS, "title");
  title.textContent = b.name + ", wire[" + b.byte + "] bit " + b.b;
  g.appendChild(title);
  g.addEventListener("mouseenter", () => inspect(b.bit, false));
  g.addEventListener("click", () => inspect(b.bit, true));
  svg.appendChild(g); nodes[b.bit] = g;
});

let mode = {kind: "group", v: "separator"};
let pinned = null;
function lit(b) {
  if (mode.kind === "all") return true;
  if (mode.kind === "byte") return b.byte === mode.v;
  return b.group === mode.v;
}
function render() {
  DATA.bits.forEach(b => nodes[b.bit].classList.toggle("on", lit(b)));
  document.querySelectorAll(".byte").forEach(e => e.setAttribute("aria-pressed", mode.kind === "byte" && +e.dataset.v === mode.v));
  document.querySelectorAll("#groups .chip").forEach(e => e.setAttribute("aria-pressed", mode.kind === "group" && e.dataset.v === mode.v));
  document.getElementById("allBtn").setAttribute("aria-pressed", mode.kind === "all");
}
function setMode(m) { mode = (mode.kind === m.kind && mode.v === m.v) ? {kind: "all"} : m; render(); }

function inspect(bit, pin) {
  if (pin) pinned = (pinned === bit ? null : bit);
  const show = pin ? pinned : bit;
  Object.values(nodes).forEach(n => n.classList.remove("hot"));
  document.querySelectorAll("td button").forEach(e => e.classList.toggle("sel", show !== null && +e.dataset.bit === show));
  const el = document.getElementById("insp");
  if (show === null || show === undefined) {
    el.innerHTML = '<p class="name">Inspector</p><p class="hint" style="margin:0">Hover or tap a segment on the glass, or a cell in the table. Tap it again to unpin.</p>';
    return;
  }
  const b = byBit[show]; const n = nodes[show];
  n.classList.add("hot"); n.style.setProperty("--hot", gcol(b.group));
  el.innerHTML = `<p class="name"><span class="dot" style="background:${gcol(b.group)}"></span>${b.name}</p>
  <dl>
   <dt>Byte</dt><dd class="mono">wire[${b.byte}] at ${hex(0x846CE4 + b.byte)}</dd>
   <dt>Bit</dt><dd class="mono">${b.b}, mask ${b.mask}</dd>
   <dt>Index</dt><dd class="mono">${b.bit} (frames ${b.bit % 3} / ${b.bit % 5} / ${b.bit % 7})</dd>
   <dt>Fed from</dt><dd class="mono">${SRC[b.byte]}</dd>
   <dt>Group</dt><dd>${GROUPS[b.group]}</dd>
  </dl><p class="hint">${b.note}</p>`;
}

const gwrap = document.getElementById("groups");
Object.entries(GROUPS).forEach(([k, v]) => {
  const c = document.createElement("button");
  c.className = "chip"; c.dataset.v = k;
  c.innerHTML = `<span class="dot" style="background:${gcol(k)}"></span>${v}`;
  c.onclick = () => setMode({kind: "group", v: k});
  gwrap.appendChild(c);
});
document.getElementById("allBtn").onclick = () => { mode = {kind: "all"}; render(); };
const pb = document.getElementById("photoBtn");
pb.onclick = () => {
  const on = pb.getAttribute("aria-pressed") !== "true";
  pb.setAttribute("aria-pressed", on); pb.textContent = on ? "Show schematic" : "Show photo";
  document.getElementById("glass").classList.toggle("showphoto", on);
};

const bw = document.getElementById("bytes");
for (let i = 0; i < 13; i++) {
  const e = document.createElement("button");
  e.className = "byte"; e.dataset.v = i;
  const lab = i === 0 ? "sep/PC" : i === 1 ? "battery" : i === 12 ? "icons" : "digit " + (12 - i);
  e.innerHTML = `[${i}]<small>${lab}</small>`;
  e.setAttribute("aria-label", "wire[" + i + "], " + lab);
  e.onclick = () => setMode({kind: "byte", v: i});
  bw.appendChild(e);
}

const t = document.getElementById("tbl");
let h = "<thead><tr><th>Byte</th>" + [0,1,2,3,4,5,6,7].map(i => `<th>bit ${i}<br>${hex(1 << i)}</th>`).join("") + "<th>Fed from</th></tr></thead><tbody>";
for (let w = 0; w < 13; w++) {
  h += `<tr><th class="mono">wire[${w}]</th>`;
  for (let i = 0; i < 8; i++) {
    const b = byBit[w * 8 + i];
    const nm = b.name.replace("Digit ", "D").replace("Battery outline (part)", "Outline*").replace("Battery bar ", "Bar ").replace("Separator ", "Sep ");
    h += `<td><button data-bit="${b.bit}" style="--c:${gcol(b.group)}">${nm}</button></td>`;
  }
  h += `<td class="src">${SRC[w]}</td></tr>`;
}
t.innerHTML = h + "</tbody>";
t.querySelectorAll("td button").forEach(e => {
  e.onmouseenter = () => inspect(+e.dataset.bit, false);
  e.onclick = () => inspect(+e.dataset.bit, true);
});
svg.addEventListener("mouseleave", () => inspect(pinned, false));
t.addEventListener("mouseleave", () => inspect(pinned, false));

render(); inspect(102, true);
</script>
'''


def main():
    data = json.load(open(os.path.join(ROOT, "analysis", "segment_map.json")))
    out = PAGE.replace("__DATA__", json.dumps(data, separators=(",", ":")))
    open(os.path.join(HERE, "segment-map.html"), "w", encoding="utf-8").write(out)
    print("wrote docs/segment-map.html", len(out), "bytes")


if __name__ == "__main__":
    main()
