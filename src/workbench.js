const $ = (id) => document.getElementById(id),
  canvas = $("scene");
const clamp = (x, a, b) => Math.max(a, Math.min(b, x)),
  fixed = (x) => x.toFixed(2);
const states = {
  DEFICIT: "Stopping deficit",
  NO_DEFICIT: "No deficit",
  INDETERMINATE: "Within uncertainty",
  INDETERMINATE_FOV_LIMITED: "Limited view",
  PRUNED: "Outside bounds",
};
const tone = (s) =>
  s === "DEFICIT" ? "bad" : s === "NO_DEFICIT" ? "clear" : s === "PRUNED" ? "" : "unknown";
let p,
  site,
  view,
  drag,
  frame,
  runFrame,
  zoom = 1,
  selection = null,
  rows = [],
  checking = false;
let remaining = 0,
  start = 0,
  r,
  layout = 0;
const specs = [
  ["dx", "Along road", "m", -30, 30, 0.25],
  ["dy", "Lateral offset", "m", -3.5, 0, 0.1],
  ["speed", "Speed", "km/h", 20, 80, 0.1],
  ["limit", "Assumed limit", "km/h", 30, 80, 1],
  ["f", "Friction", "", 0.25, 0.35, 0.01],
];
function fill(input) {
  input.style.setProperty("--fill", (100 * (input.value - input.min)) / (input.max - input.min) + "%");
}
function choose(group, index) {
  [...$(group).children].forEach((b, i) => b.setAttribute("aria-pressed", String(i === index)));
}
function load(i) {
  drag = null;
  site = presets[i];
  $("site").selectedIndex = i;
  p = {
    ...site,
    dx: 0,
    dy: 0,
    limit: site.limit ?? null,
    limitEdited: false,
    f: 0.35,
    mode: "A",
    rail: false,
    dir: 1,
    double: false,
  };
  $("title").textContent = site.name;
  $("domain").textContent = site.domain;
  $("provenance").textContent = site.stamp;
  $("stamp").textContent = site.stamp;
  $("origin").textContent =
    "Initial speed " +
    fixed(site.speed) +
    " km/h · Road envelope " +
    fixed(site.road) +
    " m · Obstruction " +
    fixed(site.length) +
    " × " +
    fixed(site.width) +
    " m.";
  zoom = 1;
  tab(false);
  applyLayout(0);
}
function applyLayout(i) {
  layout = i;
  p.rail = i === 4;
  p.dx = [1, 3, 4].includes(i) ? site.shift : 0;
  p.dy = i >= 3 ? -3 : 0;
  p.speed = i >= 2 ? Math.min(30, site.speed) : site.speed;
  p.mode = p.rail ? "B" : "A";
  zoom = 1;
  refresh();
}
function custom() {
  if (
    p.dx !== (layout === 1 || layout === 3 || layout === 4 ? site.shift : 0) ||
    p.dy !== (layout >= 3 ? -3 : 0) ||
    p.rail !== (layout === 4)
  )
    layout = 5;
}
function mode(i) {
  if (i === 2) {
    if (!p.rail || layout === 5) applyLayout(4);
    else {
      p.mode = "B";
      refresh();
    }
    return;
  }
  p.mode = i ? "B" : "A";
  if (i === 1 && p.rail) {
    p.rail = false;
    if (layout === 4) layout = 3;
  }
  refresh();
}
presets.forEach((s, i) => $("site").add(new Option(s.name, i)));
$("site").onchange = (e) => {
  const i = e.target.selectedIndex;
  load(i);
  history.replaceState(null, "", "#" + site.key);
};
$("layout").onchange = (e) => applyLayout(e.target.selectedIndex);
$("reset").onclick = () => load($("site").selectedIndex);
$("info").onclick = () => $("method").showModal();
$("close").onclick = () => $("method").close();
$("method").onclick = (e) => {
  if (e.target !== $("method")) return;
  const b = e.target.getBoundingClientRect();
  if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)
    e.target.close();
};
for (const group of ["modes", "stack", "direction"]) {
  [...$(group).children].forEach(
    (button, i) =>
      (button.onclick = () => {
        if (group === "modes") return mode(i);
        if (group === "stack") p.double = !!i;
        else p.dir = i ? -1 : 1;
        refresh();
      }),
  );
}
for (const [id, name, unit, lo, hi, step] of specs) {
  const field = document.createElement("div");
  field.className = "field";
  field.innerHTML =
    '<div class="row"><label for="' +
    id +
    '">' +
    name +
    '</label><div class="number"><input type="number" id="' +
    id +
    'Num" aria-label="' +
    name +
    " " +
    unit +
    '" step="any"><small>' +
    unit +
    '</small></div></div><input type="range" id="' +
    id +
    '">';
  $(id === "dx" || id === "dy" ? "position" : "motion").append(field);
  const slider = $(id),
    num = $(id + "Num");
  Object.assign(slider, { min: lo, max: hi, step });
  Object.assign(num, { min: lo, max: hi });
  function update(input) {
    if (
      input.value !== "" &&
      Number.isFinite(input.valueAsNumber) &&
      !(id === "speed" && p.speed < lo && input.valueAsNumber === Number(fixed(p.speed)))
    ) {
      p[id] = clamp(input.valueAsNumber, lo, hi);
      if (id === "limit") p.limitEdited = true;
    }
    if (id === "dx" || id === "dy") custom();
    refresh();
  }
  slider.oninput = () => update(slider);
  num.onchange = () => update(num);
  num.onkeydown = (e) => {
    if (e.key === "Enter") num.blur();
    if (e.key === "Escape") {
      num.value = p[id];
      num.blur();
    }
  };
}
function current() {
  return selection === null
    ? evaluate(p)
    : evaluate(p, selection.off, selection.enc, selection.mode, selection.twice);
}
function refresh() {
  pause();
  selection = null;
  if (checking) rows = matrix(p);
  $("layout").selectedIndex = layout;
  $("cost").textContent =
    layout === 5 || (layout >= 2 && layout <= 4 && p.speed > 30) || p.f !== reference
      ? "Custom / reprice required"
      : layout === 0
        ? "No works"
        : "₹" + costs[layout].toLocaleString("en-IN");
  choose("modes", p.mode === "A" ? 0 : p.rail ? 2 : 1);
  choose("stack", p.double ? 1 : 0);
  choose("direction", p.dir === 1 ? 0 : 1);
  $("modeNote").textContent =
    p.mode === "A"
      ? p.rail
        ? "Fixed crossing · 20 m rail in place"
        : "Fixed at the original crossing."
      : p.rail
        ? "Walk around the 20 m guardrail."
        : "Step out 1 m beyond the bus nose.";
  $("speedNote").textContent =
    p.speed < 20
      ? "Measured V85 is below the 20 km/h slider minimum."
      : layout >= 2 && layout <= 4 && p.speed > 30
        ? "Speed overrides the 30 km/h calming assumption."
        : "";
  for (const [id] of specs) {
    const val = id === "limit" && p.limit === null ? 60 : p[id];
    $(id).value = val;
    $(id + "Num").value = id === "limit" && p.limit === null ? "" : Number(fixed(val));
    $(id + "Num").placeholder = id === "limit" && p.limit === null ? "—" : "";
    fill($(id));
  }
  $("warning").hidden = p.f === reference;
  if (checking) drawGrid();
  readout();
}
function readout() {
  pause();
  r = current();
  const state = r.pruned ? "PRUNED" : r.state,
    bound = r.bound ? "≥ " : "",
    colour = tone(state);
  $("status").textContent = states[state];
  $("status").className = $("margin").className = colour;
  $("ssdTitle").textContent = p.f === reference ? "Required SSD" : "Sensitivity SSD";
  $("distance").textContent = r.pruned ? "—" : bound + fixed(r.d);
  $("ssd").textContent = fixed(r.ssd);
  $("margin").textContent = r.pruned ? "—" : bound + (r.margin > 0 ? "+" : "") + fixed(r.margin);
  $("referenceSpeed").textContent = r.pruned ? "—" : bound + fixed(r.ref);
  $("posted").textContent =
    p.limit === null
      ? "Posted limit unverified"
      : (p.speed <= p.limit ? "Within" : "Above") +
        (p.limitEdited ? " entered " : " assumed ") +
        p.limit +
        " km/h limit";
  $("detail").textContent = r.pruned
    ? "Outside the mapped area or opposing lane constraint."
    : (r.bound ? "Visible at entry · lower bound. " : "") +
      "Uncertainty ±" +
      fixed(r.eps) +
      " m" +
      (r.redirected ? " · Rail end" : "");
  $("mobileResult").firstElementChild.textContent =
    states[state] + "   " + (r.pruned ? "" : $("margin").textContent + " m");
  const max = Math.max(r.d, r.ssd, 1);
  $("ruler").replaceChildren();
  if (!r.pruned)
    for (const [name, d, color] of [
      ["Available", r.d, "#00765b"],
      ["Required", r.ssd, "#363d40"],
    ]) {
      const label = document.createElement("span"),
        bar = document.createElement("div"),
        v = document.createElement("i"),
        n = document.createElement("b");
      label.textContent = name;
      v.style.width = (100 * d) / max + "%";
      v.style.background = color;
      bar.append(v);
      n.textContent = (name === "Available" ? bound : "") + fixed(d) + " m";
      $("ruler").append(label, bar, n);
    }
  $("caseName").textContent = selection
    ? "Case " +
      (rows.indexOf(selection) + 1) +
      " · " +
      selection.off +
      " m · " +
      (selection.twice ? "2 buses" : "1 bus")
    : "";
  $("clearCase").hidden = !selection;
  $("caseName").textContent += selection
    ? " · " + (selection.mode === "A" ? "Crossing" : r.redirected ? "Rail end" : "Bus front")
    : "";
  $("caseName").title = "Return to layout";
  $("caseName").hidden = !selection;
  start = Math.min(r.extent, Math.max(22, Math.min(38, r.d + 9)));
  remaining = Math.max(0, start);
  for (const id of ["play", "reveal", "scrub"]) $(id).disabled = r.pruned;
  redraw();
}
function redraw() {
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(() => {
    view = paint(canvas, p, r, remaining, zoom, start, drag);
    $("sight").textContent = r.pruned ? "Unscored" : view.blocked ? "View blocked" : "Clear sightline";
    $("sight").className = r.pruned ? "" : view.blocked ? "bad" : "clear";
    $("scrub").value = start > 0 ? 1000 * (1 - remaining / start) : 0;
    fill($("scrub"));
    $("remaining").textContent = r.pruned ? "—" : fixed(remaining) + " m to target";
    $("fit").textContent = zoom === 1 ? "Fit" : Math.round(100 * zoom) + "%";
    $("out").disabled = zoom <= 0.5;
    $("in").disabled = zoom >= 2;
  });
}
function pause() {
  if (!runFrame) return;
  cancelAnimationFrame(runFrame);
  runFrame = null;
  $("play").innerHTML = playIcon;
  $("play").setAttribute("aria-label", "Play modelled approach");
  $("play").title = "Play modelled approach";
}
const playIcon = $("play").innerHTML;
$("play").onclick = () => {
  if (runFrame) return pause();
  if (remaining <= 0 || remaining > start) remaining = start;
  let last = performance.now();
  $("play").innerHTML = '<svg viewBox="0 0 24 24"><path stroke-width="4" d="M8 4v16m8-16v16"/></svg>';
  $("play").setAttribute("aria-label", "Pause");
  $("play").title = "Pause";
  function tick(now) {
    remaining = Math.max(0, remaining - ((now - last) * p.speed) / 3600);
    last = now;
    redraw();
    if (remaining === 0) pause();
    else runFrame = requestAnimationFrame(tick);
  }
  runFrame = requestAnimationFrame(tick);
};
$("scrub").oninput = (e) => {
  pause();
  remaining = start * (1 - e.target.value / 1000);
  redraw();
};
$("reveal").onclick = () => {
  pause();
  remaining = r.d;
  start = Math.max(start, r.d);
  redraw();
};
for (const id of ["in", "out", "fit"])
  $(id).onclick = () => {
    zoom = id === "fit" ? 1 : clamp(zoom + (id === "in" ? 0.25 : -0.25), 0.5, 2);
    redraw();
  };
canvas.onpointerdown = (e) => {
  if (!view) return;
  const b = canvas.getBoundingClientRect();
  if (
    Math.abs(e.clientX - b.left - view.x) > view.w / 2 + 9 ||
    Math.abs(e.clientY - b.top - view.y) > view.h / 2 + 9
  )
    return;
  drag = {
    x: e.clientX,
    y: e.clientY,
    dx: p.dx,
    dy: p.dy,
    sx: view.sx,
    sy: view.sy,
    origin: view.origin,
  };
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove = (e) => {
  if (!drag) return;
  p.dx = clamp(Math.round((drag.dx + (e.clientX - drag.x) / drag.sx) * 4) / 4, -30, 30);
  p.dy = clamp(Math.round((drag.dy - (e.clientY - drag.y) / drag.sy) * 10) / 10, -3.5, 0);
  custom();
  refresh();
};
canvas.onpointerup = canvas.onpointercancel = () => {
  drag = null;
  redraw();
};
function drawGrid() {
  const grid = $("tiles");
  grid.replaceChildren();
  const count = (a) =>
    a.filter((v) => v.state === "DEFICIT").length + "/" + a.filter((v) => v.state !== "PRUNED").length;
  $("headline").textContent =
    count(rows) +
    " deficits · A " +
    count(rows.filter((v) => v.mode === "A")) +
    " · B " +
    count(rows.filter((v) => v.mode === "B"));
  for (const label of ["Offset", "1 bus · 0 m", "2 buses · 0 m", "1 bus · 1 m", "2 buses · 1 m"]) {
    const cell = document.createElement("span");
    cell.textContent = label;
    if (label !== "Offset") cell.style.gridColumn = "span 2";
    grid.append(cell);
  }
  for (const off of [-15, 0, 15]) {
    const tag = document.createElement("span");
    tag.textContent = (off > 0 ? "+" : "") + off + " m";
    grid.append(tag);
    for (const enc of [0, 1])
      for (const twice of [false, true])
        for (const mode of ["A", "B"]) {
          const s = rows.find(
            (v) => v.off === off && v.enc === enc && v.twice === twice && v.mode === mode,
          );
          const b = document.createElement("button");
          b.className = tone(s.state);
          b.textContent = mode + " " + ({ DEFICIT: "D", NO_DEFICIT: "N", PRUNED: "–" }[s.state] || "?");
          const detail =
            "Case " +
            (rows.indexOf(s) + 1) +
            " · " +
            mode +
            " · " +
            (twice ? "Two buses" : "One bus") +
            " · " +
            off +
            " m offset · " +
            enc +
            " m encroachment · " +
            states[s.state] +
            (s.state === "PRUNED" ? "" : " · " + (s.bound ? "≥ " : "") + fixed(s.margin) + " m");
          b.title = detail;
          b.setAttribute("aria-label", detail);
          b.setAttribute("aria-pressed", String(s === selection));
          b.onclick = () => {
            grid
              .querySelectorAll("button")
              .forEach((c) => c.setAttribute("aria-pressed", String(b === c)));
            selection = s;
            $("rowDetail").textContent = detail;
            readout();
          };
          grid.append(b);
        }
  }
  $("rowDetail").textContent = selection
    ? grid.querySelector("[aria-pressed=true]").title
    : "Select a case to inspect it on the plan. D deficit · N no deficit · ? uncertain · – excluded.";
}
function tab(show) {
  $("clearCase").hidden = !selection;
  checking = show;
  $("stress").setAttribute("aria-pressed", String(show));
  $("overview").setAttribute("aria-pressed", String(!show));
  $("reading").hidden = show;
  $("check").hidden = !show;
  if (show) {
    if (!selection) rows = matrix(p);
    drawGrid();
  }
}
$("overview").onclick = () => tab(false);
$("stress").onclick = () => tab(true);
$("run").onclick = () => {
  tab(true);
  $("dock").scrollIntoView({ block: "nearest" });
};
$("clearCase").onclick = () => {
  selection = null;
  refresh();
};
$("caseName").onclick = () => {
  selection = null;
  refresh();
};
$("back").onclick = () => $("plan").scrollIntoView();
new IntersectionObserver(([e]) =>
  $("mobileResult").classList.toggle("visible", !e.isIntersecting),
).observe($("tabs"));
$("export").onclick = () => {
  const data = [
    [
      "site",
      "source",
      "layout",
      "cost_inr_estimate",
      "dx_m",
      "dy_m",
      "guardrail_m",
      "direction",
      "speed_kmh",
      "assumed_limit_kmh",
      "f",
      "model",
      "case",
      "offset_m",
      "encroachment_m",
      "mode",
      "buses",
      "reveal_m",
      "lower_bound",
      "ssd_m",
      "margin_m",
      "status",
    ],
  ];
  matrix(p).forEach((s, i) => {
    const v = evaluate(p, s.off, s.enc, s.mode, s.twice);
    data.push([
      p.name,
      p.stamp,
      $("layout").selectedOptions[0].text,
      costs[layout] ?? "",
      p.dx,
      p.dy,
      p.rail ? 20 : 0,
      p.dir,
      p.speed,
      p.limit === null ? "" : p.limit,
      p.f,
      p.f === reference ? "Continuous passenger car" : $("warning").textContent,
      i + 1,
      s.off,
      s.enc,
      s.mode,
      s.twice ? 2 : 1,
      v.pruned ? "" : v.d,
      v.bound,
      v.ssd,
      v.pruned ? "" : v.margin,
      s.state,
    ]);
  });
  const csv = data
    .map((row) => row.map((c) => '"' + String(c).replaceAll('"', '""') + '"').join(","))
    .join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff", csv], { type: "text/csv" }));
  a.download = "ojhal-" + site.key + "-scenarios.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
};
function openSite() {
  load(
    Math.max(
      0,
      presets.findIndex((s) => s.key === location.hash.slice(1)),
    ),
  );
  tab(false);
}
openSite();
addEventListener("hashchange", openSite);
new ResizeObserver(redraw).observe(canvas);
document.fonts.ready.then(redraw);
