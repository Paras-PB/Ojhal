// All geometry lives in road coordinates. This projection only changes the drawing.
function paint(canvas, p, r, remaining, zoom, start, drag) {
  const ctx = canvas.getContext("2d"),
    W = canvas.clientWidth,
    H = canvas.clientHeight;
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  if (canvas.width !== Math.round(W * ratio) || canvas.height !== Math.round(H * ratio)) {
    canvas.width = Math.round(W * ratio);
    canvas.height = Math.round(H * ratio);
  }
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  const small = W < 560;
  // Frame the entire manoeuvre, including both ends of a fixed barrier.
  const anchors = [
    p.crossing,
    r.tx,
    r.tx - p.dir * (start + 5),
    ...r.boxes.flatMap((b) => [b.x - b.l / 2, b.x + b.l / 2]),
  ];
  if (p.rail) anchors.push(r.rail, r.rail + 20);
  const left = Math.min(...anchors),
    right = Math.max(...anchors),
    pad = small ? 38 : 52;
  const base = Math.min(W / (small ? 62 : 82), (W - 2 * pad) / Math.max(1, right - left));
  const sx = drag ? drag.sx : base * zoom;
  const centre = clamp(
    p.crossing - (0.05 * W) / base,
    right - (W / 2 - pad) / base,
    left + (W / 2 - pad) / base,
  );
  const origin = drag
    ? drag.origin
    : zoom <= 1
      ? centre
      : clamp(centre, r.tx - (W / 2 - pad) / sx, r.tx + (W / 2 - pad) / sx);
  const sy = (H - 118) / (p.road + 8.5),
    top = H * 0.48 - sy * p.road * 0.5;
  const X = (x) => W / 2 + (x - origin) * sx,
    Y = (y) => top + (p.road - y) * sy;
  const floor = Y(0),
    edge = Y(p.road),
    cx = X(p.crossing);
  const box = r.boxes[0];
  function rect(x, y, w, h, c, rad = 0) {
    ctx.fillStyle = c;
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, rad);
    ctx.fill();
  }
  function line(x, y, u, v, c, width = 1, dash = []) {
    ctx.strokeStyle = c;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(u, v);
    ctx.stroke();
    ctx.setLineDash([]);
  }
  function text(label, x, y, c = "#38403e", align = "center", size = 12) {
    ctx.fillStyle = c;
    ctx.font = "500 " + size + "px Plex, sans-serif";
    ctx.textAlign = align;
    ctx.textBaseline = "middle";
    ctx.fillText(label, x, y);
  }
  rect(0, 0, W, H, "#e9ece8");
  for (let i = -70; i <= 70; i += 2) {
    const x = X(p.crossing + i);
    if (x < 0 || x > W) continue;
    line(x, 0, x, H, i % 10 ? "#4654540a" : "#46545417");
  }
  for (let y = top % 22; y < H; y += 22) line(0, y, W, y, "#4654540b");
  // Pavement, kerb joints and schematic lane guides.
  for (const y of [edge - 9, floor]) {
    rect(0, y, W, 9, "#c9cecb");
    for (let x = (cx % 32) - 32; x < W; x += 32) line(x, y, x, y + 9, "#acb3b1");
    line(0, y + 4, W, y + 4, "#e3e7e6");
  }
  rect(0, edge, W, floor - edge, "#51575a");
  for (const y of [edge + 5, floor - 5]) line(0, y, W, y, "#e1e3dd", 1.5);
  const bands = ["chennai", "del2"].includes(p.key) ? 3 : 2;
  for (let i = 1; i < bands; i++) {
    const y = Y((i * p.road) / bands);
    line(0, y, W, y, "#f7f5e799", 1.5, [22, 18]);
  }
  // Hypothetical crossing, always anchored to the original site.
  const stripe = Math.max(10, 2.7 * sx);
  for (let y = edge + 10; y < floor - 10; y += 10) rect(cx - stripe / 2, y, stripe, 5, "#dfe3dfad");
  line(cx, edge - 21, cx, edge, "#7b8580", 1, [3, 3]);
  if (!small && edge > 94 && (cx > 340 || edge > 120))
    text("Crossing", cx, edge - 31, "#434d48", "center", 12);
  // Build the angular silhouette from the pedestrian, clipped to the plan.
  for (const b of r.boxes) {
    const pts = [
      [-1, 1],
      [1, 1],
      [-1, -1],
      [1, -1],
    ].map(([i, j]) => [b.x + (i * b.l) / 2, b.y + (j * b.w) / 2]);
    const base = Math.atan2(b.y - r.ty, b.x - r.tx);
    function angle([x, y]) {
      const a = Math.atan2(y - r.ty, x - r.tx) - base;
      return Math.atan2(Math.sin(a), Math.cos(a));
    }
    pts.sort((a, b) => angle(a) - angle(b));
    const near = [pts[0], pts[3]],
      far = near.map(([x, y]) => [r.tx + (x - r.tx) * 500, r.ty + (y - r.ty) * 500]);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, edge - 8, W, Math.min(H - 53, floor + sy * 4.8) - edge + 8);
    ctx.clip();
    ctx.beginPath();
    [...near, ...far.reverse()].forEach(([x, y]) => ctx.lineTo(X(x), Y(y)));
    ctx.closePath();
    ctx.fillStyle = "#dc48243f";
    ctx.fill();
    ctx.strokeStyle = "#c9422a99";
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.clip();
    for (let i = -H; i < W; i += 10) line(i, H, i + H, 0, "#ff876961", 1);
    ctx.restore();
  }
  if (p.dy < -0.5) {
    const x = X(p.x + p.dx),
      w = sx * (p.length + 7);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x - w / 2, floor);
    ctx.lineTo(x - w / 2 + 2 * sx, Y(p.dy) - 2);
    ctx.lineTo(x + w / 2 - 2 * sx, Y(p.dy) - 2);
    ctx.lineTo(x + w / 2, floor);
    ctx.strokeStyle = "#707875";
    ctx.setLineDash([5, 4]);
    ctx.stroke();
    ctx.restore();
  }
  function vehicle(x, y, w, h, dir, bus) {
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(dir, 1);
    const glass = "#243238",
      metal = bus ? "#ffba32" : "#f6f8f8";
    ctx.shadowBlur = 4;
    ctx.shadowOffsetY = 3;
    ctx.shadowColor = "#09182166";
    rect(-w / 2, -h / 2, w, h, glass, Math.min(h / 3, 6));
    ctx.shadowColor = "transparent";
    rect(-w / 2 + 1, -h / 2 + 1, w - 2, h - 2, metal, bus ? 4 : 8);
    for (const sign of [-1, 1]) {
      const count = bus ? 8 : 2;
      for (let i = 0; i < count; i++)
        rect(
          w * (-0.41 + (i * 0.73) / count),
          sign * h * 0.42 - 1,
          (w * 0.61) / count,
          Math.max(1, h * 0.06),
          glass,
          1,
        );
      rect(w * 0.32, sign * h * 0.5 - 2, w * 0.045, 4, glass, 1);
      rect(-w * 0.495, sign * h * 0.31 - 2, 2, 4, "#d43626");
      rect(w * 0.47, sign * h * 0.31 - 2, 2, 4, "#fff7cf");
    }
    rect(-w * 0.465, -h * 0.34, w * 0.07, h * 0.68, glass, 2);
    rect(w * 0.32, -h * 0.37, w * 0.13, h * 0.74, glass, 2);
    if (bus) {
      rect(-w * 0.34, -h * 0.32, w * 0.6, h * 0.64, "#ffcc60", 2);
      for (const f of [-0.22, 0.12]) {
        rect(w * f, -h * 0.19, w * 0.12, h * 0.38, "#dc941e", 2);
        for (let i = 1; i < 5; i++)
          line(w * (f + i * 0.024), -h * 0.16, w * (f + i * 0.024), h * 0.16, "#a5611f", 0.7);
      }
      if (w > 85) text("BUS", -w * 0.005, 0, "#482c08", "center", 10);
    } else {
      rect(-w * 0.32, -h * 0.34, w * 0.19, h * 0.68, glass, 4);
      rect(w * 0.1, -h * 0.37, w * 0.18, h * 0.74, glass, 3);
      rect(-w * 0.15, -h * 0.31, w * 0.27, h * 0.62, "#dce6e8", 2);
    }
    ctx.restore();
  }
  const front = r.tx - p.dir * remaining,
    eye = front - p.dir * eyeSetback;
  const blocked = r.blocked(eye),
    y = Y(r.lane),
    tx = X(r.tx),
    ty = Y(r.ty);
  const carX = X(front - 2.15 * p.dir);
  vehicle(carX, y, 4.3 * sx, Math.min(sy * 1.76, 3 * sx), p.dir, false);
  for (const b of r.boxes) vehicle(X(b.x), Y(b.y), sx * b.l, sy * b.w, 1, true);
  if (p.rail) {
    const ry = Y(p.y + p.dy + p.width / 2 + p.offset);
    line(X(r.rail), ry, X(r.rail + 20), ry, "#192929", 4);
    for (let i = 0; i <= 20; i += 2) rect(X(r.rail + i) - 1.5, ry - 4, 3, 8, "#536765");
  }
  if (!r.pruned) {
    const visible = blocked ? "#ff9678" : "#65f4bd";
    let endX = tx,
      endY = ty;
    if (blocked) {
      let low = 0,
        high = 1;
      for (let j = 0; j < 18; j++) {
        const k = (low + high) / 2;
        if (
          r.boxes.some((b) => hit(eye, r.lane, eye + k * (r.tx - eye), r.lane + k * (r.ty - r.lane), b))
        )
          high = k;
        else low = k;
      }
      endX = X(eye) + low * (tx - X(eye));
      endY = y + low * (ty - y);
      rect(endX - 3, endY - 3, 6, 6, "#ff856c", 3);
    }
    line(X(eye), y, endX, endY, "#1f272880", 3.5);
    line(X(eye), y, endX, endY, visible, 2.2, blocked ? [6, 4] : []);
    rect(X(eye) - 3, y - 3, 6, 6, "#162526", 3);
    if (!r.bound && r.d > 0) {
      const reveal = X(r.tx - p.dir * r.d);
      line(reveal, y - 17, reveal, y + 17, "#9bffcc", 1.6);
    }
  }
  rect(tx - 8, ty - 8, 16, 16, "#f8faf7", 8);
  rect(tx - 6, ty - 6, 12, 12, "#103837", 6);
  rect(tx - 3, ty - 3, 6, 6, "#82ffd0", 3);
  const yLabel = Math.min(H - 59, Math.max(ty + 30, floor + 30));
  if (yLabel > ty + 17 && tx > 31 && tx < W - 31) {
    line(tx, ty + 8, tx, yLabel - 8, "#24302f", 1);
    rect(tx - 34, yLabel - 7, 68, 15, "#e9ece8df", 2);
    text("Pedestrian", tx, yLabel, "#233531", "center", small ? 10 : 12);
  }
  if (carX < 0 || carX > W)
    text(
      p.dir > 0 ? "→ Car" : "Car ←",
      carX < 0 ? 10 : W - 10,
      y,
      "white",
      carX < 0 ? "left" : "right",
    );
  const marker = H - 47;
  line(0, marker, W, marker, "#aab3af");
  for (let dx = -100; dx <= 100; dx++) {
    const x = X(p.crossing + dx);
    if (x < 8 || x > W - 8) continue;
    line(x, marker, x, marker + (dx % 5 ? 3 : 6), "#8d9994");
    if (dx % (sx > 15 ? 5 : 10) === 0) text(dx + " m", x, marker + 14, "#525f5a", "center", 10);
  }
  return { x: X(box.x), y: Y(box.y), w: box.l * sx, h: box.w * sy, sx, sy, blocked, origin };
}
