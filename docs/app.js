/* Finance Attack Radar front end: renders docs/data.json (built by `python -m radar collect`). */
const fmtPct = v => (v == null ? "–" : `${(+v).toFixed(v >= 10 ? 1 : 2)}%`);
const fmtChange = v => (v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(1)}%`);
const FIN = /financ|bank|insur|invest|capital market|fintech|payment/i;
const tip = document.getElementById("tip");
const showTip = (e, html) => { tip.innerHTML = html; tip.style.opacity = 1; tip.style.left = `${e.clientX + 12}px`; tip.style.top = `${e.clientY + 12}px`; };
const hideTip = () => { tip.style.opacity = 0; };
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const when = ts => new Date(ts).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });

function toggles(el, options, initial, onChange) {
  let current = initial;
  el.innerHTML = options.map(([v, label]) => `<button data-v="${v}" class="${v === current ? "on" : ""}">${label}</button>`).join("");
  el.querySelectorAll("button").forEach(b => b.onclick = () => {
    current = b.dataset.v;
    el.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b));
    onChange(current);
  });
}

function shareTable(el, rows, { highlight = () => false, max } = {}) {
  if (!rows || !rows.length) { el.innerHTML = `<tr><td class="empty">No data yet.</td></tr>`; return; }
  const top = max ?? d3.max(rows, r => r.share) ?? 1;
  el.innerHTML = rows.map(r => `<tr><td style="width:46%">${esc(r.name)}</td>
    <td style="width:38%"><div class="bar ${highlight(r) ? "fin" : ""}" style="width:${Math.max(2, r.share / top * 100)}%"></div></td>
    <td class="num">${fmtPct(r.share)}</td></tr>`).join("");
}

async function main() {
  const [data, countries, world] = await Promise.all([
    fetch("data.json", { cache: "no-store" }).then(r => r.json()),
    fetch("countries.json").then(r => r.json()),
    fetch("https://cdn.jsdelivr.net/npm/world-atlas@2/countries-110m.json").then(r => r.json()),
  ]);

  document.getElementById("updated").textContent =
    `Updated ${when(data.generated_at)} · ${data.history.snapshots} snapshot(s) stored since ${when(data.history.since)}`;
  const errs = Object.keys(data.errors || {});
  if (errs.length) document.getElementById("warnings").innerHTML =
    `<div class="warn">Some Radar endpoints failed on the last refresh (${errs.map(esc).join(", ")}); those panels show the last available data or are empty.</div>`;

  // ---------------------------------------------------------------- KPIs
  const fv = data.finance.vertical, fi = data.finance.industry;
  const kpi = (label, value, cls, small) => `<div class="panel kpi"><small>${label}</small><b class="${cls || ""}">${value}</b><small>${small}</small></div>`;
  const ch = data.change_24h || {};
  const spikeCount = Object.values(data.spikes_recent || {}).reduce((a, v) => a + v.length, 0);
  document.getElementById("kpis").innerHTML = [
    kpi("Web (L7) attack activity", fmtChange(ch.l7), ch.l7 > 0 ? "up" : "down", "last 24h vs previous 24h"),
    kpi("Network (L3/4) DDoS activity", fmtChange(ch.l3), ch.l3 > 0 ? "up" : "down", "last 24h vs previous 24h"),
    kpi("Aimed at the finance sector", fmtPct(fv.share_24h), "",
        `of web attacks, 24h${fv.rank ? ` · #${fv.rank} of ${fv.of} sectors` : ""}`),
    kpi("Spikes detected", spikeCount, spikeCount ? "up" : "", "in the last 48 hours"),
  ].join("");

  // ---------------------------------------------------------------- map + top table
  const geo = topojson.feature(world, world.objects.countries);
  const byNum = {}; for (const [a2, c] of Object.entries(countries)) byNum[String(+c.num)] = a2;
  const W = 960, H = 470;
  const proj = d3.geoNaturalEarth1().fitSize([W, H], geo);
  const path = d3.geoPath(proj);
  const svg = d3.select("#map").append("svg").attr("viewBox", `0 0 ${W} ${H}`);
  svg.append("path").attr("d", path({ type: "Sphere" })).attr("fill", "#081226");
  const shapes = svg.append("g").selectAll("path").data(geo.features).join("path").attr("class", "country").attr("d", path);

  const labels = { l7: "web (layer 7)", l3: "network-layer DDoS (layer 3/4)", target: "targeted", origin: "originating" };
  let layer = "l7", direction = "target";
  function drawMap() {
    const rows = data.top[`${layer}_top_${direction}`] || [];
    const share = Object.fromEntries(rows.map(r => [r.code, r]));
    const max = d3.max(rows, r => r.share) || 1;
    const color = d3.scaleSequentialSqrt(t => d3.interpolateRgbBasis(["#14213D", "#1F4FB8", "#4C8DFF", "#BFD8FF"])(t)).domain([0, max]);
    shapes.attr("fill", f => { const r = share[byNum[String(+f.id)]]; return r ? color(r.share) : "#111B33"; })
      .on("mousemove", (e, f) => {
        const a2 = byNum[String(+f.id)], r = share[a2];
        showTip(e, `<b>${esc(r?.name || countries[a2]?.name || f.properties.name)}</b><br>${r ? fmtPct(r.share) + " of " + labels[layer] + " attacks " + (direction === "target" ? "landing here" : "coming from here") : "not in the top 50"}`);
      }).on("mouseleave", hideTip);
    document.getElementById("map-note").textContent =
      `Countries shaded by their share of ${labels[layer]} attacks ${labels[direction]} there, last 24 hours. Origin is where attack traffic appears to come from, which often reflects botnets and cloud hosting rather than the attacker's location.`;
    document.getElementById("top-title").textContent = `Top ${direction === "target" ? "targeted" : "origin"} locations · ${layer === "l7" ? "L7" : "L3/4"}`;
    shareTable(document.getElementById("top-table"), rows.slice(0, 12));
  }
  const mt = document.getElementById("map-toggles");
  mt.innerHTML = `<span class="tl"></span><span class="td"></span>`;
  toggles(mt.querySelector(".tl"), [["l7", "Web attacks (L7)"], ["l3", "DDoS (L3/4)"]], layer, v => { layer = v; drawMap(); });
  toggles(mt.querySelector(".td"), [["target", "Targets"], ["origin", "Origins"]], direction, v => { direction = v; drawMap(); });
  mt.style.gap = "14px";
  drawMap();

  // ---------------------------------------------------------------- series chart
  let hours = 168;
  function drawSeries() {
    const el = document.getElementById("series"); el.innerHTML = "";
    const cw = 960, chh = 270, m = { t: 30, r: 16, b: 26, l: 36 };
    const sv = d3.select(el).append("svg").attr("viewBox", `0 0 ${cw} ${chh}`);
    const lines = [["l7", "#4C8DFF", "Web (L7)"], ["l3", "#F5B947", "DDoS (L3/4)"]]
      .map(([k, c, n]) => { const s = data.series[k]; if (!s) return null;
        const pts = s.ts.map((t, i) => ({ t: new Date(t), v: s.values[i] })).slice(-hours); return { k, c, n, pts }; }).filter(Boolean);
    if (!lines.length) { el.innerHTML = `<div class="empty">No data yet.</div>`; return; }
    const x = d3.scaleTime().domain(d3.extent(lines.flatMap(l => l.pts), p => p.t)).range([m.l, cw - m.r]);
    const y = d3.scaleLinear().domain([0, 1]).range([chh - m.b, m.t]);
    sv.append("g").attr("class", "axis").attr("transform", `translate(0,${chh - m.b})`).call(d3.axisBottom(x).ticks(8));
    sv.append("g").attr("class", "axis").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(4));
    for (const l of lines) {
      sv.append("path").datum(l.pts).attr("fill", "none").attr("stroke", l.c).attr("stroke-width", 1.6)
        .attr("d", d3.line().x(p => x(p.t)).y(p => y(p.v)));
      const sp = (data.spikes_recent[l.k] || []).map(s => ({ t: new Date(s.ts), v: s.value, r: s.ratio })).filter(s => s.t >= x.domain()[0]);
      sv.append("g").selectAll("circle").data(sp).join("circle").attr("cx", s => x(s.t)).attr("cy", s => y(s.v)).attr("r", 4)
        .attr("fill", "#FF6B5B").on("mousemove", (e, s) => showTip(e, `<b>${l.n} spike</b><br>${when(s.t)}<br>${s.r}× the 7-day median`)).on("mouseleave", hideTip);
    }
    const lg = sv.append("g").attr("transform", `translate(${m.l + 4},8)`);
    lines.forEach((l, i) => { lg.append("rect").attr("x", i * 130).attr("y", 0).attr("width", 12).attr("height", 3).attr("fill", l.c);
      lg.append("text").attr("x", i * 130 + 18).attr("y", 5).attr("fill", "#8C9AB8").attr("font-size", 12).text(l.n); });
  }
  toggles(document.getElementById("series-toggles"), [["168", "7 days"], ["24", "24 hours"]], "168", v => { hours = +v; drawSeries(); });
  drawSeries();

  // ---------------------------------------------------------------- finance spotlight
  const names = a => a.map(n => `"${esc(n)}"`).join(", ");
  document.getElementById("fin-note").innerHTML =
    `Radar classifies targets two ways. The broad <b>${names(fv.names) || "Finance"}</b> sector received ${fmtPct(fv.share_24h)} of mitigated web attack requests in the last 24 hours` +
    (fi.names.length ? `; the narrower <b>${names(fi.names)}</b> industry, ${fmtPct(fi.share_24h)}${fi.rank ? ` (#${fi.rank} of ${fi.of})` : ""}.` : ".") +
    ` Daily share below: Radar's 7-day breakdown plus every day stored since monitoring began.`;
  const fe = document.getElementById("fin-trend");
  const finLines = [[fv.daily, "#F5B947", "Finance sector"], [fi.daily, "#4C8DFF", "Financial Services industry"]].filter(l => l[0].length >= 2);
  if (!finLines.length) fe.innerHTML = `<div class="empty">The trend appears after two days of data.</div>`;
  else {
    const cw = 560, chh = 230, m = { t: 30, r: 12, b: 26, l: 40 };
    const sv = d3.select(fe).append("svg").attr("viewBox", `0 0 ${cw} ${chh}`);
    const all = finLines.flatMap(l => l[0].map(d => ({ t: new Date(d.day), v: d.share })));
    const x = d3.scaleTime().domain(d3.extent(all, p => p.t)).range([m.l, cw - m.r]);
    const y = d3.scaleLinear().domain([0, (d3.max(all, p => p.v) || 1) * 1.15]).nice().range([chh - m.b, m.t]);
    sv.append("g").attr("class", "axis").attr("transform", `translate(0,${chh - m.b})`).call(d3.axisBottom(x).ticks(6));
    sv.append("g").attr("class", "axis").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(4).tickFormat(v => v + "%"));
    finLines.forEach(([rows, c, n], i) => {
      const pts = rows.map(d => ({ t: new Date(d.day), v: d.share }));
      sv.append("path").datum(pts).attr("fill", "none").attr("stroke", c).attr("stroke-width", 2).attr("d", d3.line().x(p => x(p.t)).y(p => y(p.v)));
      sv.append("g").selectAll("circle").data(pts).join("circle").attr("cx", p => x(p.t)).attr("cy", p => y(p.v)).attr("r", 3).attr("fill", c)
        .on("mousemove", (e, p) => showTip(e, `<b>${n}</b><br>${p.t.toISOString().slice(0, 10)}: ${fmtPct(p.v)}`)).on("mouseleave", hideTip);
      sv.append("rect").attr("x", m.l + 4 + i * 200).attr("y", 8).attr("width", 12).attr("height", 3).attr("fill", c);
      sv.append("text").attr("x", m.l + 22 + i * 200).attr("y", 13).attr("fill", "#8C9AB8").attr("font-size", 12).text(n);
    });
  }
  const it = document.getElementById("ind-toggles");
  const drawInd = v => shareTable(document.getElementById("industries"), v === "v" ? data.verticals : data.industries, { highlight: r => FIN.test(r.name) });
  toggles(it, [["v", "Sectors"], ["i", "Industries"]], "v", drawInd);
  drawInd("v");
  shareTable(document.getElementById("mitigation"), data.mitigation.map(r => ({ ...r, name: r.name.replace(/_/g, " ") })));
  shareTable(document.getElementById("vectors"), data.l3_vectors);

  // ---------------------------------------------------------------- movers + spike log
  const mv = data.movers.l7_target || [];
  document.getElementById("movers-note").textContent = mv.length
    ? `Change in each country's share of targeted web attacks since ${mv[0].since}`
    : "Builds up automatically: needs a week of stored snapshots to compare against.";
  document.getElementById("movers").innerHTML = mv.length
    ? `<tr><th>Country</th><th class="num">Before</th><th class="num">Now</th><th class="num">Change</th></tr>` +
      mv.map(r => `<tr><td>${esc(r.name)}</td><td class="num">${fmtPct(r.before)}</td><td class="num">${fmtPct(r.share)}</td>
        <td class="num ${r.delta > 0 ? "up" : "down"}">${r.delta > 0 ? "+" : ""}${r.delta.toFixed(2)} pts</td></tr>`).join("")
    : `<tr><td class="empty">No comparison yet.</td></tr>`;
  const sl = data.spike_log || [];
  document.getElementById("spikes").innerHTML = sl.length
    ? `<tr><th>Hour</th><th>Layer</th><th class="num">× median</th></tr>` +
      sl.slice(0, 15).map(s => `<tr><td>${when(s.ts)}</td><td>${s.layer === "l7" ? "Web (L7)" : "DDoS (L3/4)"}</td><td class="num">${s.ratio}×</td></tr>`).join("")
    : `<tr><td class="empty">No spikes detected yet.</td></tr>`;
}

main().catch(e => {
  document.querySelector("main").insertAdjacentHTML("afterbegin",
    `<div class="warn">Could not load dashboard data (${esc(e.message)}). Run <code>python -m radar collect</code> to create docs/data.json.</div>`);
});
