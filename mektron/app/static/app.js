const BASE = location.pathname.replace(/\/+$/, "");
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c =>
  ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
const api = async (p, o) => {
  const r = await fetch(BASE + p, o);
  if (r.status === 401) { location.replace(BASE + "/login.html"); throw new Error("locked"); }
  return r.json();
};
let tab = "home", genre = null, sliders = {}, tpbOk = true;

function nav(t) {
  tab = t;
  document.querySelectorAll("nav a").forEach(a => a.classList.toggle("on", a.dataset.t === t));
  render();
}
document.querySelectorAll("nav a").forEach(a => a.onclick = () => nav(a.dataset.t));

async function lock() {
  await fetch(BASE + "/api/auth/lock", { method: "POST" });
  location.replace(BASE + "/login.html");
}
if ($("#lockb")) $("#lockb").onclick = lock;

async function stats() {
  const s = await api("/api/stats");
  $("#stats").innerHTML = `${s.queued} active<br>${s.holds} on hold<br>${s.completed} in library<br>${s.watched} watched`;
}

$("#q").onkeydown = async e => {
  if (e.key !== "Enter") return;
  const q = e.target.value.trim(); if (!q) return;
  const r = await api("/api/search?q=" + encodeURIComponent(q));
  $("#view").innerHTML = `<section><div class="shead"><h2>Results</h2></div>
    <div class="grid">${r.map(m => card(m)).join("")}</div></section>`;
};

function card(m) {
  const go = `open('${esc(m.imdb_id)}','${esc(m.kind)}')`;
  return `<div class="card"><img src="${esc(m.poster)}" loading="lazy" alt="" onclick="${go}">
    <div class="b"><h3 onclick="${go}">${esc(m.title)}</h3>
    <div class="meta">${esc(m.year)} · ${esc(m.kind)}</div>
    <button class="p" onclick="event.stopPropagation();req('${esc(m.imdb_id)}','${esc(m.kind)}')">Request</button>
    <button onclick="event.stopPropagation();req('${esc(m.imdb_id)}','${esc(m.kind)}',1)">Hold</button>
    </div></div>`;
}

async function req(id, kind, hold) {
  await api("/api/request", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ imdb_id: id, kind, hold: !!hold }) });
  stats();
}

async function open(id, kind) {
  const m = await api(`/api/meta/${id}?kind=${kind}`);
  const rel = await api(`/api/releases/${id}?kind=${kind}&title=${encodeURIComponent(m.title)}&year=${m.year || ""}`);
  const credits = [
    m.director ? `<b>Director:</b> ${esc(m.director)}` : "",
    m.writers ? `<b>Writers:</b> ${esc(m.writers)}` : "",
    m.cast ? `<b>Cast:</b> ${esc(m.cast)}` : "",
    m.awards ? `<b>Awards:</b> ${esc(m.awards)}` : ""
  ].filter(Boolean).join("<br>");
  $("#view").innerHTML = `<div class="detail">
    <img class="poster" src="${esc(m.poster)}" alt="">
    <div><span class="tag">${esc(m.kind)}</span><h1>${esc(m.title)}</h1>
      <div class="pills">${(m.genres || []).map(g => `<span class="pill flat">${esc(g)}</span>`).join("")}</div>
      <div class="meta">${esc(m.year)} · ${m.rating || "—"} · ${m.runtime || "—"} min · ${esc(m.release_date)}</div>
      <p class="ov">${esc(m.overview)}</p>
      ${credits ? `<p class="note">${credits}</p>` : ""}
      <p><button class="btn p" onclick="req('${esc(id)}','${esc(kind)}')">Request</button>
         <button class="btn ghost" onclick="req('${esc(id)}','${esc(kind)}',1)">Hold</button>
         ${m.trailer ? `<a class="btn ghost" href="https://www.youtube.com/watch?v=${esc(m.trailer)}" target="_blank" rel="noopener">Trailer</a>` : ""}
         ${m.imdb_url ? `<a class="btn ghost" href="${esc(m.imdb_url)}" target="_blank" rel="noopener">IMDb</a>` : ""}</p>
      <h2 style="font-size:15px;margin:22px 0 4px">Releases (${rel.length})</h2>
      ${rel.length ? rel.map(r => `<div class="rel"><b>${esc(r.name)}</b>
        <span class="seeds">▲ ${r.seeders}</span>
        <span class="meta">${(r.size / 1073741824).toFixed(1)} GB</span>
        <span class="meta">${r.trusted ? "trusted" : ""}</span></div>`).join("")
        : `<p class="note">Nothing with enough seeders yet — a hold will grab it the moment it appears.</p>`}
    </div></div>`;
}

async function render() {
  if ($("#warn")) $("#warn").classList.toggle("hidden", tpbOk);
  const v = $("#view");
  if (tab === "home") {
    const items = await api("/api/discover");
    const hero = items[0];
    v.innerHTML = (hero ? `<div class="hero"><img class="bg" src="${esc(hero.backdrop || hero.poster)}" alt="">
        <div class="in"><span class="tag">● ${esc(hero.kind)}</span><h1>${esc(hero.title)}</h1>
          <div class="pills">${JSON.parse(hero.genres || "[]").slice(0, 4)
            .map(g => `<span class="pill flat">${esc(g)}</span>`).join("")}</div>
          <p>${esc(hero.overview)}</p>
          <button class="btn p" onclick="open('${esc(hero.imdb_id)}','${esc(hero.kind)}')">Details</button>
          <button class="btn ghost" onclick="req('${esc(hero.imdb_id)}','${esc(hero.kind)}')">Request</button>
        </div></div>` : "") +
      `<section><div class="shead"><h2>Continue Watching</h2></div><div class="rail" id="cont"></div></section>
      <section><div class="shead"><h2>You Might Like</h2></div>
        <div class="grid">${items.slice(1).map(m => card(m)).join("")}</div></section>`;
    const log = await api("/api/log?limit=12");
    $("#cont").innerHTML = log.length ? log.map(l => `<div class="tile" onclick="nav('watchlist')">
      <div class="cap"><b>${esc(l.title)}</b><span>${esc(l.source)}</span></div>
      <div class="bar"><i style="width:${Math.min(100, l.percent || 0)}%"></i></div></div>`).join("")
      : `<p class="note">Nothing watched yet — Plex and Audiobookshelf activity lands here.</p>`;
  }
  if (tab === "explore") {
    const items = await api("/api/discover");
    v.innerHTML = `<section><div class="shead"><h2>Explore</h2></div>
      <div class="grid">${items.map(m => card(m)).join("")}</div></section>`;
  }
  if (tab === "genres") {
    const g = await api("/api/genres");
    v.innerHTML = `<section><div class="shead"><h2>Genres</h2></div>
      <div class="pills">${g.map(x => `<span class="pill ${genre === x ? "on" : ""}"
        onclick="genre=genre==='${esc(x)}'?null:'${esc(x)}';nav('genres')">${esc(x)}</span>`).join("")}</div></section>
      <section><div class="grid" id="gg"></div></section>`;
    if (genre) {
      const items = await api("/api/discover?genre=" + encodeURIComponent(genre));
      $("#gg").innerHTML = items.map(m => card(m)).join("");
    }
  }
  if (tab === "watchlist") {
    const rows = await api("/api/requests");
    v.innerHTML = `<section><div class="shead"><h2>Watchlist</h2></div>${rows.map(r => `
      <div class="row"><img src="${esc(r.poster)}" alt="">
        <div style="flex:1"><b>${esc(r.title)}</b> <span class="meta">${esc(r.year)}</span><br>
        ${r.status === "unreleased" ? `<span class="badge b-unrel">NOT RELEASED — held</span>`
          : r.status === "downloading" ? `<span class="badge b-dl">${esc(r.progress)}%</span>`
          : r.status === "completed" ? `<span class="badge b-done">in library</span>`
          : `<span class="meta">${esc(r.status)}</span>`}</div>
        ${["hold","unreleased"].includes(r.status) ? `<button class="sbtn" onclick="api('/api/requests/${r.id}/cancel',{method:'POST'}).then(render)">Cancel</button>` : ""}
        ${r.status === "failed" ? `<button class="sbtn" onclick="api('/api/requests/${r.id}/retry',{method:'POST'}).then(render)">Retry</button>` : ""}
      </div>`).join("")}</section>`;
  }
  if (tab === "downloads") {
    const rows = (await api("/api/requests")).filter(r => ["searching","queued","downloading"].includes(r.status));
    v.innerHTML = `<section><div class="shead"><h2>Downloads</h2></div>${rows.length ? rows.map(r => `
      <div class="row"><div style="flex:1"><b>${esc(r.torrent_name || r.title)}</b>
        <div class="prog" style="margin-top:6px"><i style="width:${esc(r.progress)}%"></i></div>
        <div class="meta">${esc(r.progress)}% · ▲ ${esc(r.seeders)} · ${((r.size || 0) / 1073741824).toFixed(1)} GB</div></div>
      </div>`).join("") : `<p class="note">No active transfers.</p>`}</section>`;
  }
  if (tab === "settings") {
    v.innerHTML = `<section><div class="shead"><h2>Discovery mix</h2></div>
      <div class="sliders">${["movies","shows","anime","audiobooks"].map(k => `
        <div><label>${k}<b id="v-${k}"></b></label><input id="s-${k}" type="range" min="0" max="100"></div>`).join("")}</div>
      <p class="note">Each slider weights how much of that type fills Home and Explore, and how eagerly it is grabbed. Values save on release.</p>
      </section>`;
    ["movies","shows","anime","audiobooks"].forEach(k => {
      const el = $("#s-" + k);
      el.value = sliders[k] ?? 50;
      $("#v-" + k).textContent = el.value;
      el.oninput = () => $("#v-" + k).textContent = el.value;
      el.onchange = () => {
        sliders = Object.fromEntries(["movies","shows","anime","audiobooks"].map(x => [x, +$("#s-" + x).value]));
        api("/api/settings/sliders", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(sliders) });
      };
    });
  }
}

(async () => {
  try {
    const s = await api("/api/auth");
    tpbOk = s.tpb_configured;
    if ($("#warn")) {
      $("#warn").classList.toggle("hidden", tpbOk);
      if (!tpbOk) $("#warn").textContent = "Source URL not set — add one in the add-on Configuration tab.";
    }
    const cfg = await api("/api/settings");
    sliders = cfg.sliders || {};
    render();
    stats();
    setInterval(stats, 15000);
    setInterval(() => { if (["downloads","watchlist"].includes(tab)) render(); }, 5000);
  } catch (e) {}
})();
