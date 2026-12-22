const BASE = location.pathname.replace(/\/+$/, "");
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c =>
  ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
const api = (p, o) => fetch(BASE + p, o).then(r => r.json());
let tab = "home", genre = null, sliders = {};

function nav(t) {
  tab = t;
  document.querySelectorAll("nav a").forEach(a => a.classList.toggle("on", a.dataset.t === t));
  render();
}
document.querySelectorAll("nav a").forEach(a => a.onclick = () => nav(a.dataset.t));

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
  return `<div class="card"><img src="${esc(m.poster)}" loading="lazy" alt="">
    <div class="b"><h3>${esc(m.title)}</h3>
    <div class="meta">${esc(m.year)} · ${esc(m.kind)}</div>
    <button class="p" onclick="req('${esc(m.imdb_id)}','${esc(m.kind)}')">Request</button>
    <button onclick="req('${esc(m.imdb_id)}','${esc(m.kind)}',1)">Hold</button>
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
  $("#view").innerHTML = `<div class="detail">
    <img class="poster" src="${esc(m.poster)}" alt="">
    <div><span class="tag">${esc(m.kind)}</span><h1>${esc(m.title)}</h1>
      <div class="pills">${(m.genres || []).map(g => `<span class="pill flat">${esc(g)}</span>`).join("")}</div>
      <div class="meta">${esc(m.year)} · ${m.rating || "—"} · ${m.runtime || "—"} min · ${esc(m.release_date)}</div>
      <p class="ov">${esc(m.overview)}</p>
      <p><button class="btn p" onclick="req('${esc(id)}','${esc(kind)}')">Request</button>
         <button class="btn ghost" onclick="req('${esc(id)}','${esc(kind)}',1)">Hold</button></p>
      <h2 style="font-size:15px;margin:22px 0 4px">Releases (${rel.length})</h2>
      ${rel.length ? rel.map(r => `<div class="rel"><b>${esc(r.name)}</b>
        <span class="seeds">▲ ${r.seeders}</span>
        <span class="meta">${(r.size / 1073741824).toFixed(1)} GB</span>
        <span class="meta">${r.trusted ? "trusted" : ""}</span></div>`).join("")
        : `<p class="note">Nothing with enough seeders yet — a hold will grab it the moment it appears.</p>`}
    </div></div>`;
}

async function render() {
  $("#warn").classList.toggle("hidden", tpbOk);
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

let started = false, tpbOk = true;

async function gate() {
  const s = await api("/api/auth");
  tpbOk = s.tpb_configured;
  $("#warn").classList.toggle("hidden", tpbOk);
  if (!tpbOk) $("#warn").textContent = "Pirate Bay URL not set — add a mirror in the add-on Configuration tab.";
  if (s.unlocked) { $("#gate").classList.add("hidden"); start(); return; }
  $("#view").innerHTML = "";
  $("#gate").classList.remove("hidden");
  $("#gate").innerHTML = s.configured
    ? `<form class="card-gate" onsubmit="return unlock(event)"><h2>Locked</h2>
        <p class="note">Enter the panel password.</p>
        <input id="pw" type="password" autofocus placeholder="Password">
        <button class="btn p" type="submit">Unlock</button>
        <div class="note" id="gerr"></div></form>`
    : `<form class="card-gate" onsubmit="return setup(event)"><h2>Set a password</h2>
        <p class="note">Blank until now. Choose one, 4 characters minimum.</p>
        <input id="pw" type="password" autofocus placeholder="New password">
        <input id="pw2" type="password" placeholder="Repeat">
        <button class="btn p" type="submit">Save</button>
        <div class="note" id="gerr"></div></form>`;
}

async function post(pw, path) {
  const r = await fetch(BASE + path, { method: "POST",
    headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: pw }) });
  if (!r.ok) { $("#gerr").textContent = (await r.json()).detail || "failed"; return false; }
  return true;
}

async function setup(e) {
  e.preventDefault();
  if ($("#pw").value !== $("#pw2").value) { $("#gerr").textContent = "Passwords differ"; return false; }
  if (await post($("#pw").value, "/api/auth/setup")) gate();
  return false;
}

async function unlock(e) {
  e.preventDefault();
  if (await post($("#pw").value, "/api/auth/unlock")) gate();
  return false;
}

function start() {
  if (started) return;
  started = true;
  api("/api/settings").then(s => { sliders = s.sliders || {}; render(); });
  stats();
  setInterval(stats, 15000);
  setInterval(() => { if (["downloads","watchlist"].includes(tab)) render(); }, 5000);
}

gate();
