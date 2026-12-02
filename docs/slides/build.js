// Builds Face2Sliders_CAS_templates.pptx (5 slide templates in the CAS Studio look)
// plus preview.html, an HTML drawing of the same shapes for visual checks.
const fs = require("fs");
const path = require("path");
const sharp = require("sharp");
const pptxgen = require("pptxgenjs");

const ASSETS = process.argv[2]; // html/assets folder of the repo
const OUT = process.argv[3];
const FONT = "Nunito";

const C = {
  navy: "0A2A55", navyDeep: "061A38", blue: "1A6CC0", blueDark: "0B427F", blueDeep: "062D5A",
  blueLight: "58ADE6", chrome: "CFE2F4", sky2: "A2CDEE", green: "4DB82E", greenLight: "A8F07A",
  greenDeep: "1D6F10", ink: "17324D", muted: "4F6E8C", line: "A7D3F0", well: "E3F2FC",
  peach: "F5B184", ice: "6FB9EC", casHead: "4A6A95", tile: "DCE9F7", neg: "9B3B0E",
};

// ---------- tiny scene description shared by the pptx writer and the HTML preview ----------
const slides = [];
let cur;
function newSlide(bg, notes) { cur = { bg, notes, els: [] }; slides.push(cur); return cur; }
const add = (e) => cur.els.push(e);
const rect = (x, y, w, h, o = {}) => add({ t: "rect", x, y, w, h, ...o });
const oval = (x, y, w, h, o = {}) => add({ t: "rect", shape: "ellipse", x, y, w, h, ...o });
const text = (x, y, w, h, txt, o = {}) => add({ t: "text", x, y, w, h, txt, ...o });
const img = (p, x, y, w, h) => add({ t: "img", p, x, y, w, h });

// ---------- components ----------
function topbar(title, sub) {
  const x = 0.45, y = 0.32, w = 9.1, h = 0.66;
  rect(x - 0.05, y - 0.05, w + 0.1, h + 0.1, { r: (h + 0.1) / 2, fill: C.navyDeep, name: "Title bar rim", shadow: true });
  rect(x, y, w, h, { r: h / 2, fill: "1C5596", line: C.chrome, lw: 2, name: "Title bar" });
  rect(x + 0.3, y + 0.05, w - 0.6, h * 0.4, { r: h * 0.2, fill: "FFFFFF", alpha: 82, name: "Title bar gloss" });
  img("plumbob.png", x + 0.24, y + 0.1, 0.226, 0.46);
  text(x + 0.62, y, 5.6, h, title, { size: 24, bold: true, color: "FFFFFF", valign: "middle", name: "Title" });
  if (sub) text(x + 5.0, y, w - 5.3, h, sub, { size: 12, bold: true, color: C.chrome, align: "right", valign: "middle", name: "Subtitle" });
}

function panel(x, y, w, h, head) {
  rect(x - 0.05, y - 0.05, w + 0.1, h + 0.1, { r: 0.24, fill: C.chrome, line: C.blueDark, lw: 1.5, shadow: true, name: "Panel rim" });
  rect(x, y, w, h, { r: 0.19, fill: "FFFFFF", name: "Panel" });
  if (head) {
    rect(x + 0.08, y + 0.08, w - 0.16, 0.42, { r: 0.13, fill: C.blue, name: "Panel header" });
    rect(x + 0.14, y + 0.11, w - 0.28, 0.17, { r: 0.085, fill: "FFFFFF", alpha: 75, name: "Panel header gloss" });
    text(x + 0.26, y + 0.08, w - 0.5, 0.42, head, { size: 14, bold: true, color: "FFFFFF", valign: "middle", name: "Panel heading" });
  }
}

function orb(cx, cy, d, label, active) {
  oval(cx - d / 2 - 0.04, cy - d / 2 - 0.04, d + 0.08, d + 0.08, { fill: "FFFFFF", shadow: true, name: "Orb rim" });
  oval(cx - d / 2, cy - d / 2, d, d, { fill: active ? C.green : "8CC6F0", name: "Orb" });
  oval(cx - d * 0.33, cy - d / 2 + d * 0.06, d * 0.66, d * 0.42, { fill: active ? C.greenLight : "D9EEFD", alpha: 20, name: "Orb shine" });
  text(cx - d / 2, cy - d / 2, d, d, label, { size: Math.round(d * 30), bold: true, color: active ? "FFFFFF" : C.blueDark, align: "center", valign: "middle", name: "Orb label" });
}

function button(x, y, w, h, label, kind) {
  const green = kind === "green";
  rect(x, y, w, h, { r: h / 2, fill: green ? C.green : "EAF5FF", line: "FFFFFF", lw: 2, shadow: true, name: "Button" });
  rect(x + 0.12, y + 0.04, w - 0.24, h * 0.4, { r: h * 0.2, fill: "FFFFFF", alpha: green ? 70 : 30, name: "Button gloss" });
  text(x, y, w, h, label, { size: 13, bold: true, color: green ? "FFFFFF" : C.blueDark, align: "center", valign: "middle", name: "Button label" });
}

function chip(x, y, w, h, label, fill, color, o = {}) {
  rect(x, y, w, h, { r: h / 2, fill, line: o.line, lw: o.line ? 1 : 0, txt: label, size: o.size || 10, bold: true, color, align: "center", valign: "middle", cs: o.cs, name: o.name || "Chip" });
}

const fmt = (v) => (v > 0 ? "+" + v : v < 0 ? "−" + Math.abs(v) : "0");

// One CAS slider: name, source badge, track with thumb, MasterController value box. Range is -256..+256.
function slider(x, y, w, name, src, val) {
  const tw = w - 0.8, cx = x + tw / 2, tx = cx + (val / 256) * (tw / 2), ty = y + 0.37;
  text(x, y, tw, 0.26, name, { size: 12, bold: true, color: C.ink, valign: "middle", name: "Slider name" });
  chip(x + w - 0.62, y + 0.03, 0.62, 0.2, src, src === "EA" ? "D9ECFF" : "E8F9D9", src === "EA" ? C.blueDark : C.greenDeep, { size: 8, name: "Slider source" });
  rect(x, ty - 0.05, tw, 0.1, { r: 0.05, fill: "FFFFFF", line: C.line, lw: 0.75, name: "Slider track" });
  if (val) rect(Math.min(cx, tx), ty - 0.05, Math.abs(tx - cx), 0.1, { r: 0.05, fill: val < 0 ? C.peach : C.ice, name: "Slider fill" });
  oval(tx - 0.11, ty - 0.11, 0.22, 0.22, { fill: C.blue, line: "FFFFFF", lw: 1.5, name: "Slider thumb" });
  oval(tx - 0.06, ty - 0.085, 0.08, 0.06, { fill: "B4DCF7", name: "Slider thumb shine" });
  rect(x + w - 0.62, y + 0.24, 0.62, 0.28, { r: 0.09, fill: "FFFFFF", line: C.line, lw: 1, txt: fmt(val), size: 11, bold: true, color: val < 0 ? C.neg : C.blueDeep, align: "center", valign: "middle", name: "MasterController value" });
}

function photoSlot(x, y, w, h, title, hint) {
  rect(x, y, w, h, { r: 0.14, fill: C.well, line: "7EB6E0", lw: 1.5, dash: true, name: "Image slot (replace)" });
  text(x, y + h / 2 - 0.36, w, 0.36, title, { size: 15, bold: true, color: C.casHead, align: "center", valign: "middle", name: "Image slot label" });
  text(x + 0.15, y + h / 2, w - 0.3, 0.5, hint, { size: 10, color: C.muted, align: "center", valign: "top", name: "Image slot hint" });
}

// ---------- slide 1: title ----------
newSlide("bg-night.png", "Title slide. Replace the presenter name and date. The slider values in the panel are examples on the MasterController scale (-256 to +256).");
chip(0.6, 1.2, 3.5, 0.32, "CAS STUDIO  ·  RESEARCH UPDATE", C.blueDark, C.chrome, { line: C.blueLight, cs: 1.5, name: "Kicker" });
text(0.6, 1.68, 5.4, 0.95, "Face2Sliders", { size: 50, bold: true, color: "FFFFFF", valign: "middle", name: "Title" });
text(0.6, 2.66, 5.4, 0.45, "From one photo to Sims 3 face sliders", { size: 18, bold: true, color: C.chrome, valign: "middle", name: "Subtitle" });
text(0.6, 3.16, 5.0, 0.62, "Face shape only, with every value given on the NRaas MasterController scale", { size: 14, color: C.sky2, valign: "top", name: "Tagline" });
button(0.6, 4.2, 1.95, 0.46, "Presenter name", "green");
button(2.75, 4.2, 1.8, 0.46, "December 2026", "ghost");
panel(6.25, 1.25, 3.25, 3.6, "Face sliders");
img("plumbob-glow.png", 7.565, 0.1, 0.63, 1.0);
[["Head Width", "EA", 38], ["Jaw Height", "EA", -64], ["Eye Distance", "EA", 22], ["Nose Width", "EA", -96], ["Cheekbone Depth", "MOD", 51]]
  .forEach(([n, s, v], i) => slider(6.45, 1.9 + i * 0.57, 2.85, n, s, v));

// ---------- slide 2: process ----------
newSlide("bg-night.png", "Process slide: four numbered steps. Change the step names, the text and the goal chips. The green orb marks the final step.");
topbar("How it works", "Photo → face shape → slider fit → preset");
const steps = [
  ["Read the photo", "Find the face and its 3D landmarks in one photo.", "Goal 4"],
  ["Match the heads", "Match the photo's face to the Sims head mesh.", "Goal 5"],
  ["Fit the sliders", "Find the slider mix that best copies the face shape.", "Goal 6"],
  ["Export", "Write a slider list and a face preset for CAS.", "Goal 8"],
];
steps.forEach(([t, b, g], i) => {
  const x = 0.5 + i * 2.35, y = 1.75;
  panel(x, y, 2.05, 3.05);
  orb(x + 0.48, y + 0.02, 0.62, String(i + 1), i === 3);
  text(x + 0.2, y + 0.5, 1.7, 0.62, t, { size: 16, bold: true, color: C.ink, valign: "middle", name: "Step title" });
  text(x + 0.2, y + 1.17, 1.7, 1.2, b, { size: 14, color: C.muted, valign: "top", name: "Step text" });
  chip(x + 0.2, y + 2.55, 0.85, 0.28, g, C.well, C.blueDark, { line: C.line, name: "Step chip" });
  if (i < 3) text(x + 2.07, y + 1.3, 0.26, 0.45, "›", { size: 30, bold: true, color: C.chrome, align: "center", valign: "middle", name: "Step arrow" });
});

// ---------- slide 3: photo vs Sim showcase ----------
newSlide("bg-sky.png", "Showcase slide. Drop the photo and the CAS screenshot onto the dashed boxes, then delete the boxes. Update the slider list from the JSON result.");
topbar("Photo to Sim", "Young adult · female · half strength");
panel(0.45, 1.4, 2.75, 3.7, "Photo");
photoSlot(0.65, 2.05, 2.35, 2.45, "Your photo", "Drag a picture here, then delete this box");
chip(0.65, 4.67, 1.05, 0.26, "Young adult", C.well, C.blueDark, { line: C.line });
chip(1.8, 4.67, 0.8, 0.26, "Female", C.well, C.blueDark, { line: C.line });
panel(3.55, 1.4, 2.75, 3.7, "In CAS");
photoSlot(3.75, 2.05, 2.35, 2.45, "CAS screenshot", "Drag a picture here, then delete this box");
chip(3.75, 4.67, 1.35, 0.26, "Preset applied", "E8F9D9", C.greenDeep);
orb(3.375, 3.27, 0.46, "→", true);
panel(6.65, 1.4, 2.9, 3.7, "Top sliders");
[["Jaw Width", "EA", -88], ["Mouth Width", "EA", 64], ["Brow Height", "EA", 30], ["Nose Tip Scale", "EA", -42], ["Chin Depth", "MOD", 75]]
  .forEach(([n, s, v], i) => slider(6.85, 2.03 + i * 0.58, 2.5, n, s, v));

// ---------- slide 4: results ----------
newSlide("bg-sky.png", "Results slide: three stat tiles and a native chart. Edit the chart data in your editor's chart tool. Numbers come from test 3 (notes/goal7_evaluation.md).");
topbar("What the game shows", "Test 3 · in-game calibration");
[["116", "CAS shots per Sim, one per slider half"], ["0.91", "median match, female vs male, on sliders that move"], ["½", "default fit strength for female fits"]]
  .forEach(([n, l], i) => {
    const y = 1.4 + i * 1.27;
    panel(0.45, y, 3.05, 1.0);
    text(0.6, y, 1.15, 1.0, n, { size: 34, bold: true, color: C.blueDark, align: "center", valign: "middle", name: "Stat number" });
    text(1.8, y + 0.1, 1.6, 0.8, l, { size: 13, bold: true, color: C.ink, valign: "middle", name: "Stat label" });
  });
panel(3.85, 1.4, 5.7, 3.55, "Slider halves by agreement with the model");
add({
  t: "chart", x: 4.0, y: 2.0, w: 5.4, h: 2.85,
  labels: ["0.8 and up", "0.5 to 0.8", "Below 0.5"],
  series: [{ name: "Female", values: [18, 28, 63] }, { name: "Male", values: [20, 25, 64] }],
});

// ---------- slide 5: goal tracker ----------
newSlide("bg-night.png", "Goal tracker: one tile per goal. Change a status chip's text and colour as goals move: green = done, amber = in progress, grey = not started.");
topbar("Where the project stands", "8 goals · December 2026");
const ST = { done: ["Done", "E8F9D9", C.greenDeep], prog: ["In progress", "FFF1C9", "8A5A00"], todo: ["Not started", "E6ECF2", "4D6680"] };
[["Extract EA sliders", "done"], ["Value mapping", "todo"], ["Slider mods", "todo"], ["Photo to 3D", "todo"],
 ["Head alignment", "prog"], ["Fitting", "prog"], ["Evaluation", "prog"], ["Preset export", "prog"]]
  .forEach(([name, s], i) => {
    const x = 0.45 + (i % 4) * 2.35, y = 1.4 + Math.floor(i / 4) * 1.85;
    rect(x, y, 2.05, 1.55, { r: 0.16, fill: C.tile, line: "FFFFFF", lw: 2, shadow: true, name: "Goal tile" });
    orb(x + 0.38, y + 0.38, 0.4, String(i + 1), s === "done");
    text(x + 0.7, y + 0.16, 1.25, 0.44, "Goal " + (i + 1), { size: 11, bold: true, color: C.casHead, valign: "middle", name: "Goal number" });
    text(x + 0.2, y + 0.68, 1.75, 0.36, name, { size: 14, bold: true, color: "10305C", valign: "middle", name: "Goal name" });
    const [lab, f, c] = ST[s];
    chip(x + 0.2, y + 1.12, 1.15, 0.26, lab, f, c, { name: "Status" });
  });

// ---------- assets ----------
async function makeAssets() {
  const W = 1920, H = 1080;
  let rings = "";
  for (let r = 112; r < 2400; r += 112) rings += `<circle cx="960" cy="1242" r="${r}" fill="none" stroke="#fff" stroke-opacity="0.045" stroke-width="4"/>`;
  const night = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}">
    <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#154583"/><stop offset="0.55" stop-color="#0a2a55"/><stop offset="1" stop-color="#061a38"/></linearGradient>
    <radialGradient id="glow" cx="0.5" cy="0.34" r="0.5"><stop offset="0" stop-color="#6eb4f5" stop-opacity="0.38"/><stop offset="1" stop-color="#6eb4f5" stop-opacity="0"/></radialGradient></defs>
    <rect width="${W}" height="${H}" fill="url(#g)"/><rect width="${W}" height="${H}" fill="url(#glow)"/>${rings}
    <circle cx="154" cy="130" r="240" fill="#78befa" fill-opacity="0.16"/><circle cx="1805" cy="842" r="340" fill="#78befa" fill-opacity="0.12"/></svg>`;
  const sky = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}">
    <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#dcedfa"/><stop offset="0.6" stop-color="#a2cdee"/><stop offset="1" stop-color="#6aa9dc"/></linearGradient></defs>
    <rect width="${W}" height="${H}" fill="url(#g)"/>
    <circle cx="230" cy="194" r="120" fill="#fff" fill-opacity="0.85"/><circle cx="1632" cy="130" r="220" fill="#fff" fill-opacity="0.5"/>
    <circle cx="1344" cy="950" r="280" fill="#fff" fill-opacity="0.45"/><circle cx="480" cy="864" r="180" fill="#aae1fa" fill-opacity="0.55"/></svg>`;
  await sharp(Buffer.from(night)).png().toFile(path.join(OUT, "bg-night.png"));
  await sharp(Buffer.from(sky)).png().toFile(path.join(OUT, "bg-sky.png"));
  fs.copyFileSync(path.join(ASSETS, "plumbob.png"), path.join(OUT, "plumbob.png"));
  // Plumbob with a soft green glow baked in (pptx shapes can't blur).
  const pb = path.join(ASSETS, "plumbob.png"), pad = 60;
  const { width, height } = await sharp(pb).metadata();
  const alpha = await sharp(pb).extractChannel("alpha").toBuffer();
  const halo = await sharp({ create: { width, height, channels: 3, background: "#6ad43f" } })
    .joinChannel(alpha).extend({ top: pad, bottom: pad, left: pad, right: pad, background: { r: 0, g: 0, b: 0, alpha: 0 } })
    .blur(22).png().toBuffer();
  await sharp(halo).composite([{ input: halo }, { input: pb, top: pad, left: pad }]).png().toFile(path.join(OUT, "plumbob-glow.png"));
}

// ---------- pptx writer ----------
async function writePptx() {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9";
  pres.title = "Face2Sliders slide templates";
  pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
  for (const s of slides) {
    const sl = pres.addSlide();
    sl.background = { path: path.join(OUT, s.bg) };
    for (const e of s.els) {
      const pos = { x: e.x, y: e.y, w: e.w, h: e.h };
      if (e.t === "img") { sl.addImage({ path: path.join(OUT, e.p), ...pos, altText: "Sims 3 plumbob" }); continue; }
      if (e.t === "chart") {
        sl.addChart(pres.ChartType.bar, e.series.map((r) => ({ name: r.name, labels: e.labels, values: r.values })), {
          ...pos, barDir: "col", barGapWidthPct: 60, chartColors: [C.blue, C.green],
          showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 11, dataLabelFontBold: true, dataLabelColor: C.ink, dataLabelFontFace: FONT,
          catAxisLabelColor: C.ink, catAxisLabelFontSize: 12, catAxisLabelFontFace: FONT, catAxisLineShow: false,
          valAxisHidden: true, valAxisMaxVal: 75, valGridLine: { style: "none" }, catGridLine: { style: "none" },
          showLegend: true, legendPos: "t", legendFontSize: 12, legendFontFace: FONT, legendColor: C.ink,
        });
        continue;
      }
      const tOpts = {
        fontFace: FONT, fontSize: e.size, bold: !!e.bold, color: e.color, align: e.align || "left",
        valign: e.valign || "top", margin: 0, charSpacing: e.cs, objectName: e.name,
      };
      if (e.t === "text") { sl.addText(e.txt, { ...pos, ...tOpts, isTextBox: true }); continue; }
      const shape = e.shape === "ellipse" ? pres.ShapeType.ellipse : e.r ? pres.ShapeType.roundRect : pres.ShapeType.rect;
      const o = {
        ...pos, objectName: e.name,
        fill: { color: e.fill, transparency: e.alpha || 0 },
        line: e.line && e.lw ? { color: e.line, width: e.lw, dashType: e.dash ? "dash" : "solid" } : { type: "none" },
      };
      if (e.r && shape === pres.ShapeType.roundRect) o.rectRadius = e.r;
      if (e.shadow) o.shadow = { type: "outer", color: "000000", opacity: 0.3, blur: 8, offset: 3, angle: 90 };
      if (e.txt !== undefined) sl.addText(e.txt, { shape, ...o, ...tOpts, objectName: e.name });
      else sl.addShape(shape, o);
    }
    if (s.notes) sl.addNotes(s.notes);
  }
  await pres.writeFile({ fileName: path.join(OUT, "Face2Sliders_CAS_templates.pptx") });
}

// ---------- HTML preview (96 px per inch) ----------
function writePreview() {
  const P = 96, px = (v) => (v * P).toFixed(1) + "px";
  const html = slides.map((s) => {
    const body = s.els.map((e) => {
      const box = `left:${px(e.x)};top:${px(e.y)};width:${px(e.w)};height:${px(e.h)};`;
      if (e.t === "img") return `<img src="${e.p}" style="position:absolute;${box}">`;
      if (e.t === "chart") {
        const max = 75, gh = e.h * P - 70;
        const groups = e.labels.map((l, i) => `<div style="flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end">
          <div style="display:flex;gap:6px;align-items:flex-end">${e.series.map((r, k) => `<div style="text-align:center;font:700 11pt Nunito;color:#${C.ink}">${r.values[i]}<div style="width:46px;height:${(r.values[i] / max) * gh}px;background:#${[C.blue, C.green][k]}"></div></div>`).join("")}</div>
          <div style="font:12pt Nunito;color:#${C.ink};margin-top:4px">${l}</div></div>`).join("");
        return `<div style="position:absolute;${box}display:flex;flex-direction:column"><div style="text-align:center;font:12pt Nunito;color:#${C.ink}">■ Female ■ Male</div><div style="flex:1;display:flex">${groups}</div></div>`;
      }
      const font = `font-family:Nunito;font-size:${(e.size * 96) / 72}px;font-weight:${e.bold ? 700 : 400};color:#${e.color};line-height:1.2;letter-spacing:${e.cs ? e.cs + "pt" : "normal"};`;
      const al = `display:flex;flex-direction:column;justify-content:${{ top: "flex-start", middle: "center", bottom: "flex-end" }[e.valign || "top"]};text-align:${e.align || "left"};`;
      if (e.t === "text") return `<div style="position:absolute;${box}${font}${al}white-space:pre-wrap;outline:1px dotted rgba(255,0,255,.0)">${e.txt}</div>`;
      const radius = e.shape === "ellipse" ? "50%" : e.r ? px(Math.min(e.r, Math.min(e.w, e.h) / 2)) : "0";
      const border = e.line && e.lw ? `border:${(e.lw * 96) / 72}px ${e.dash ? "dashed" : "solid"} #${e.line};` : "";
      const op = e.alpha ? `opacity:${1 - e.alpha / 100};` : "";
      const sh = e.shadow ? "box-shadow:0 3px 8px rgba(0,0,0,.3);" : "";
      const inner = e.txt !== undefined ? `<div style="${font}${al}height:100%">${e.txt}</div>` : "";
      return `<div style="position:absolute;${box}box-sizing:border-box;background:#${e.fill};border-radius:${radius};${border}${op}${sh}">${inner}</div>`;
    }).join("\n");
    return `<div class="slide" style="background-image:url(${s.bg})">${body}</div>`;
  }).join("\n");
  fs.writeFileSync(path.join(OUT, "preview.html"), `<!doctype html><html><head><meta charset="utf-8">
  <link href="https://fonts.googleapis.com/css2?family=Nunito:wght@400;700&display=swap" rel="stylesheet">
  <style>body{margin:0;background:#333}.slide{position:relative;width:960px;height:540px;background-size:cover;overflow:hidden;margin-bottom:20px}</style>
  </head><body>${html}</body></html>`);
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  await makeAssets();
  await writePptx();
  writePreview();
  console.log("built", slides.length, "slides");
})();
