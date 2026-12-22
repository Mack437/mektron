// TODO: add `$("#warn").classList.toggle("hidden", tpbOk);` as the first line inside render()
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
