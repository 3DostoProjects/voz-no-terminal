# Voz no Terminal: painel web local
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
"""Painel web de administração.

Roda local em http://127.0.0.1:8787 (start.sh --admin).

Hot-reload sem IPC: o loop de voz relê modes.json/state.json a cada turno,
então modo ativo e perfis editados aqui valem na interação seguinte.
Mudanças no .env (áudio, modelo, chaves) exigem reiniciar o loop — a UI avisa.
"""

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "app"))

import llm_openai  # noqa: E402
import memory_store  # noqa: E402
import modes as modes_mod  # noqa: E402
from session_logger import LOGS_DIR, log_event  # noqa: E402

ENV_FILE = BASE_DIR / ".env"
BACKUPS_DIR = BASE_DIR / "backups"

# Chaves do .env editáveis pelo painel (whitelist). Todas exigem restart.
ENV_WHITELIST = [
    "OPENAI_MODEL",
    "OPENAI_MAX_OUTPUT_TOKENS",
    "OPENAI_TEMPERATURE",
    "OPENAI_REASONING_EFFORT",
    "OPENAI_ENABLE_WEB_SEARCH",
    "OPENAI_WEB_SEARCH_MODE",
    "ASSISTANT_SYSTEM_PROMPT",
    "STT_MODEL_SIZE",
    "AUDIO_DEVICE",
    "VAD_MODE",
    "START_SPEECH_FRAMES",
    "END_SILENCE_FRAMES",
    "RMS_MULTIPLIER",
    "RMS_FLOOR",
    "MAX_MEMORY_TURNS",
    "MEMORY_MAX_ITEMS",
    "MEMORY_SUMMARY_ENABLED",
    "MEMORY_FACTS_ENABLED",
    "MEMORY_FACTS_EVERY_TURNS",
]

app = FastAPI(title="Voz no Terminal", docs_url=None, redoc_url=None)

# O painel não tem senha: só responde ao próprio computador e recusa pedidos
# de alteração que venham de outros sites abertos no navegador.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def only_same_origin(request, call_next):
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin:
        if urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Origem não permitida."}, status_code=403)
    return await call_next(request)


# ── Helpers .env ─────────────────────────────────────────────────────────────

def _read_env_values() -> dict:
    values = {k: "" for k in ENV_WHITELIST}
    if not ENV_FILE.exists():
        return values
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        key = key.strip()
        if key in values:
            values[key] = value.strip()
    return values


def _backup_env() -> None:
    if not ENV_FILE.exists():
        return
    BACKUPS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    shutil.copy2(ENV_FILE, BACKUPS_DIR / f".env.bak_{stamp}")


def _write_env_value(key: str, value: str) -> None:
    if key not in ENV_WHITELIST:
        raise HTTPException(400, f"Chave não editável pelo painel: {key}")
    if "\n" in value or "\r" in value:
        raise HTTPException(400, "O valor precisa caber em uma linha.")

    _backup_env()
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    new_line = f"{key}={value}"
    replaced = False

    for i, line in enumerate(lines):
        if line.strip().startswith(f"{key}="):
            lines[i] = new_line
            replaced = True
            break

    if not replaced:
        lines.append(new_line)

    tmp = ENV_FILE.with_suffix(".env.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(ENV_FILE)
    log_event("admin_env_changed", key=key)


# ── Modelos de request ───────────────────────────────────────────────────────

class ModeChange(BaseModel):
    mode: str


class ModeProfileUpdate(BaseModel):
    name: str
    system_prompt: str | None = None
    temperature: float | None = None
    max_output_tokens: int | None = None


class EnvUpdate(BaseModel):
    key: str
    value: str


class FactCreate(BaseModel):
    text: str


class WebSearchToggle(BaseModel):
    enabled: bool


# ── API ──────────────────────────────────────────────────────────────────────

@app.get("/api/state")
def get_state():
    modes_data = modes_mod.load_modes()
    ws_enabled, ws_source = llm_openai.web_search_enabled()
    return {
        "active_mode": modes_mod.get_active_mode_name(),
        "modes": modes_data["modes"],
        "env": _read_env_values(),
        "memory_stats": memory_store.memory_stats(),
        "facts_count": len(memory_store.load_facts()),
        "has_summary": bool(memory_store.load_summary()),
        "web_search": {
            "enabled": ws_enabled,
            "source": ws_source,  # runtime (toggle) ou env (.env)
            "mode": llm_openai.current_web_mode(),
        },
        "hot_reload": ["active_mode", "modes", "web_search"],  # o resto exige restart
    }


@app.post("/api/websearch")
def toggle_web_search(body: WebSearchToggle):
    """Toggle de runtime (state.json) — vale no próximo turno, sem reiniciar."""
    modes_mod.save_state(web_search_enabled=body.enabled)
    log_event("admin_web_search_toggled", enabled=body.enabled)
    return {"ok": True, "enabled": body.enabled}


@app.post("/api/mode")
def change_mode(body: ModeChange):
    try:
        profile = modes_mod.set_active_mode(body.mode)
    except ValueError as e:
        raise HTTPException(400, str(e))
    log_event("admin_mode_changed", mode=body.mode)
    return {"ok": True, "active_mode": profile["name"]}


@app.post("/api/modes")
def update_mode_profile(body: ModeProfileUpdate):
    data = modes_mod.load_modes()
    if body.name not in data["modes"]:
        raise HTTPException(400, f"Modo desconhecido: {body.name}")

    profile = data["modes"][body.name]
    if body.system_prompt is not None:
        profile["system_prompt"] = body.system_prompt.strip()
    if body.temperature is not None:
        profile["temperature"] = max(0.0, min(2.0, body.temperature))
    if body.max_output_tokens is not None:
        profile["max_output_tokens"] = max(50, min(4000, body.max_output_tokens))

    modes_mod.save_modes(data)
    log_event("admin_mode_profile_updated", mode=body.name)
    return {"ok": True, "profile": profile}


@app.post("/api/env")
def update_env(body: EnvUpdate):
    _write_env_value(body.key.strip(), body.value.strip())
    return {"ok": True, "restart_required": True}


@app.get("/api/memory")
def get_memory():
    return {
        "stats": memory_store.memory_stats(),
        "turns": memory_store.load_memory().get("turns", []),
        "facts": memory_store.load_facts(),
        "summary": memory_store.load_summary(),
    }


@app.post("/api/memory/clear")
def clear_memory():
    memory_store.clear_memory()
    log_event("admin_memory_cleared")
    return {"ok": True}


@app.post("/api/facts")
def create_fact(body: FactCreate):
    added = memory_store.add_fact(body.text, source="painel")
    return {"ok": True, "added": added}


@app.delete("/api/facts")
def delete_facts(query: str):
    removed = memory_store.remove_facts(query)
    log_event("admin_facts_removed", query=query, count=len(removed))
    return {"ok": True, "removed": removed}


@app.post("/api/summary/clear")
def clear_summary():
    memory_store.save_summary("")
    return {"ok": True}


@app.get("/api/logs")
def get_logs(lines: int = 100):
    path = LOGS_DIR / f"session_{datetime.now().strftime('%Y-%m-%d')}.jsonl"
    if not path.exists():
        return {"lines": [], "file": path.name}
    content = path.read_text(encoding="utf-8").splitlines()[-lines:]
    parsed = []
    for line in content:
        try:
            parsed.append(json.loads(line))
        except Exception:
            continue
    return {"lines": parsed, "file": path.name}


# ── Página única ─────────────────────────────────────────────────────────────

_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>Voz no Terminal</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><rect width='100' height='100' rx='22' fill='%23101418'/><text x='50' y='72' font-size='60' text-anchor='middle'>🎙️</text></svg>">
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { font-family: -apple-system, "Segoe UI", sans-serif; background:#101418; color:#e6e8ea; margin:0; }
  header { padding:14px 22px; background:#161c22; border-bottom:1px solid #263038; display:flex; align-items:center; gap:16px; }
  h1 { font-size:17px; margin:0; color:#7dd3fc; }
  #status { font-size:13px; color:#9aa4ad; }
  nav { display:flex; gap:4px; padding:10px 22px 0; }
  nav button { background:none; border:none; color:#9aa4ad; padding:8px 14px; cursor:pointer; font-size:14px; border-bottom:2px solid transparent; }
  nav button.active { color:#7dd3fc; border-color:#7dd3fc; }
  main { padding:18px 22px; max-width:960px; }
  section { display:none; } section.active { display:block; }
  .card { background:#161c22; border:1px solid #263038; border-radius:10px; padding:16px; margin-bottom:14px; }
  .card h2 { font-size:14px; margin:0 0 12px; color:#7dd3fc; }
  label { display:block; font-size:12px; color:#9aa4ad; margin:10px 0 4px; }
  input, textarea, select { width:100%; background:#0d1116; border:1px solid #2c3844; color:#e6e8ea; border-radius:6px; padding:8px; font-size:13px; font-family:inherit; }
  textarea { min-height:90px; resize:vertical; }
  button.action { background:#0369a1; color:#fff; border:none; border-radius:6px; padding:8px 16px; margin-top:10px; cursor:pointer; font-size:13px; }
  button.action:hover { background:#0284c7; }
  button.danger { background:#7f1d1d; }
  .row { display:flex; gap:12px; flex-wrap:wrap; } .row > div { flex:1; min-width:180px; }
  .modes-switch { display:flex; gap:8px; }
  .modes-switch button { flex:1; padding:12px; border-radius:8px; border:1px solid #2c3844; background:#0d1116; color:#e6e8ea; cursor:pointer; font-size:14px; }
  .modes-switch button.on { border-color:#22c55e; color:#22c55e; font-weight:600; }
  .notice { font-size:12px; color:#fbbf24; margin-top:8px; }
  .ok { color:#22c55e; }
  #wsToggle { margin-left:auto; border:1px solid #2c3844; background:#0d1116; color:#e6e8ea;
    border-radius:20px; padding:7px 16px; cursor:pointer; font-size:13px; }
  #wsToggle.on { border-color:#22c55e; color:#22c55e; }
  #wsToggle.off { border-color:#f87171; color:#f87171; }
  table { width:100%; border-collapse:collapse; font-size:12px; }
  td, th { padding:6px 8px; border-bottom:1px solid #1f2830; text-align:left; vertical-align:top; }
  th { color:#9aa4ad; font-weight:500; }
  .fact-del { color:#f87171; cursor:pointer; background:none; border:none; font-size:12px; }
  pre { background:#0d1116; border-radius:6px; padding:10px; font-size:11px; overflow:auto; max-height:420px; }
  #toast { position:fixed; bottom:20px; right:20px; background:#164e2e; color:#bbf7d0; padding:10px 18px; border-radius:8px; font-size:13px; display:none; }
</style>
</head>
<body>
<header>
  <h1>Voz no Terminal</h1>
  <span id="status">carregando…</span>
  <button id="wsToggle" title="Toggle de runtime — vale no próximo turno, sem reiniciar">🌐 …</button>
</header>
<nav>
  <button data-tab="modos" class="active">Modos</button>
  <button data-tab="config">Configuração</button>
  <button data-tab="memoria">Memória</button>
  <button data-tab="logs">Logs</button>
</nav>
<main>

<section id="tab-modos" class="active">
  <div class="card">
    <h2>Modo ativo <span style="color:#22c55e;font-size:11px">(vale no próximo turno, sem reiniciar)</span></h2>
    <div class="modes-switch" id="modeSwitch"></div>
  </div>
  <div class="card">
    <h2>Editar perfil do modo</h2>
    <label>Modo</label>
    <select id="profSelect"></select>
    <label>Prompt do sistema</label>
    <textarea id="profPrompt"></textarea>
    <div class="row">
      <div><label>Temperatura (0–2)</label><input id="profTemp" type="number" step="0.1" min="0" max="2"></div>
      <div><label>Máx. tokens de saída</label><input id="profTokens" type="number" min="50" max="4000"></div>
    </div>
    <button class="action" onclick="saveProfile()">Salvar perfil</button>
    <div class="notice">Perfis também são hot-reload: valem no turno seguinte.</div>
  </div>
</section>

<section id="tab-config">
  <div class="card">
    <h2>Variáveis do .env <span class="notice" style="display:inline">(exigem reiniciar o loop de voz)</span></h2>
    <div id="envFields"></div>
  </div>
</section>

<section id="tab-memoria">
  <div class="card">
    <h2>Fatos (longo prazo)</h2>
    <table id="factsTable"><thead><tr><th>Fato</th><th>Origem</th><th></th></tr></thead><tbody></tbody></table>
    <label>Novo fato</label>
    <input id="newFact" placeholder="Ex.: Prefiro respostas em graus Celsius">
    <button class="action" onclick="addFact()">Adicionar fato</button>
  </div>
  <div class="card">
    <h2>Resumo de conversas antigas (médio prazo)</h2>
    <pre id="summaryBox">—</pre>
    <button class="action danger" onclick="clearSummary()">Apagar resumo</button>
  </div>
  <div class="card">
    <h2>Turnos recentes (curto prazo) — <span id="memStats"></span></h2>
    <table id="turnsTable"><thead><tr><th>Quando</th><th>Você</th><th>Assistente</th></tr></thead><tbody></tbody></table>
    <button class="action danger" onclick="clearMemory()">Apagar histórico de turnos</button>
  </div>
</section>

<section id="tab-logs">
  <div class="card">
    <h2>Log da sessão de hoje <button class="action" style="margin:0 0 0 10px;padding:4px 10px" onclick="loadLogs()">Atualizar</button></h2>
    <pre id="logsBox">—</pre>
  </div>
</section>

</main>
<div id="toast"></div>

<script>
const $ = (s) => document.querySelector(s);
let STATE = null;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

function toast(msg, ok=true) {
  const t = $("#toast");
  t.textContent = msg;
  t.style.background = ok ? "#164e2e" : "#7f1d1d";
  t.style.color = ok ? "#bbf7d0" : "#fecaca";
  t.style.display = "block";
  setTimeout(() => t.style.display = "none", 2500);
}

async function api(path, opts) {
  const r = await fetch(path, opts ? {headers:{"Content-Type":"application/json"}, ...opts} : undefined);
  if (!r.ok) { const e = await r.json().catch(()=>({detail:r.statusText})); throw new Error(e.detail); }
  return r.json();
}

document.querySelectorAll("nav button").forEach(b => b.onclick = () => {
  document.querySelectorAll("nav button").forEach(x => x.classList.remove("active"));
  document.querySelectorAll("main section").forEach(x => x.classList.remove("active"));
  b.classList.add("active");
  $("#tab-" + b.dataset.tab).classList.add("active");
  if (b.dataset.tab === "memoria") loadMemory();
  if (b.dataset.tab === "logs") loadLogs();
});

async function loadState() {
  STATE = await api("/api/state");
  $("#status").innerHTML = `modo ativo: <b class="ok">${esc(STATE.active_mode)}</b> · ${STATE.memory_stats} · ${STATE.facts_count} fatos`;

  const ws = STATE.web_search;
  const wsBtn = $("#wsToggle");
  wsBtn.className = ws.enabled ? "on" : "off";
  wsBtn.textContent = ws.enabled
    ? `🌐 Busca web: LIGADA (${ws.mode})`
    : "🌐 Busca web: DESLIGADA";
  wsBtn.onclick = async () => {
    await api("/api/websearch", {method:"POST", body: JSON.stringify({enabled: !ws.enabled})});
    toast(ws.enabled ? "Busca web desativada" : "Busca web ativada — atenção ao custo extra", !ws.enabled ? true : true);
    loadState();
  };

  const sw = $("#modeSwitch"); sw.innerHTML = "";
  for (const [name, p] of Object.entries(STATE.modes)) {
    const b = document.createElement("button");
    b.textContent = p.label || name;
    b.className = name === STATE.active_mode ? "on" : "";
    b.onclick = async () => { await api("/api/mode", {method:"POST", body: JSON.stringify({mode:name})}); toast("Modo " + name + " ativado"); loadState(); };
    sw.appendChild(b);
  }

  const sel = $("#profSelect");
  if (!sel.options.length) {
    for (const name of Object.keys(STATE.modes)) {
      const o = document.createElement("option"); o.value = name; o.textContent = name; sel.appendChild(o);
    }
    sel.onchange = fillProfile;
  }
  fillProfile();

  const env = $("#envFields"); env.innerHTML = "";
  for (const [key, value] of Object.entries(STATE.env)) {
    const wrap = document.createElement("div");
    wrap.innerHTML = `<label>${key}</label>`;
    const inp = document.createElement("input"); inp.value = value; inp.id = "env_" + key;
    inp.onkeydown = (e) => { if (e.key === "Enter") saveEnv(key); };
    const btn = document.createElement("button"); btn.className = "action"; btn.style.marginLeft = "0";
    btn.textContent = "Salvar"; btn.onclick = () => saveEnv(key);
    wrap.appendChild(inp); wrap.appendChild(btn);
    env.appendChild(wrap);
  }
}

function fillProfile() {
  const p = STATE.modes[$("#profSelect").value];
  if (!p) return;
  $("#profPrompt").value = p.system_prompt || "";
  $("#profTemp").value = p.temperature;
  $("#profTokens").value = p.max_output_tokens;
}

async function saveProfile() {
  await api("/api/modes", {method:"POST", body: JSON.stringify({
    name: $("#profSelect").value,
    system_prompt: $("#profPrompt").value,
    temperature: parseFloat($("#profTemp").value),
    max_output_tokens: parseInt($("#profTokens").value),
  })});
  toast("Perfil salvo — vale no próximo turno"); loadState();
}

async function saveEnv(key) {
  await api("/api/env", {method:"POST", body: JSON.stringify({key, value: $("#env_" + key).value})});
  toast(key + " salvo — reinicie o loop de voz para aplicar");
}

async function loadMemory() {
  const m = await api("/api/memory");
  $("#memStats").textContent = m.stats;
  $("#summaryBox").textContent = m.summary || "(sem resumo ainda)";
  const ft = $("#factsTable tbody"); ft.innerHTML = "";
  for (const f of m.facts) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${esc(f.text)}</td><td>${esc(f.source)}</td>`;
    const td = document.createElement("td");
    const del = document.createElement("button"); del.className = "fact-del"; del.textContent = "remover";
    del.onclick = async () => { await api("/api/facts?query=" + encodeURIComponent(f.text), {method:"DELETE"}); loadMemory(); loadState(); };
    td.appendChild(del); tr.appendChild(td); ft.appendChild(tr);
  }
  const tt = $("#turnsTable tbody"); tt.innerHTML = "";
  for (const t of m.turns.slice().reverse()) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${esc((t.timestamp||"").replace("T"," ").replace("Z",""))}</td><td>${esc(t.user)}</td><td>${esc(t.assistant)}</td>`;
    tt.appendChild(tr);
  }
}

async function addFact() {
  const text = $("#newFact").value.trim();
  if (!text) return;
  const r = await api("/api/facts", {method:"POST", body: JSON.stringify({text})});
  toast(r.added ? "Fato adicionado" : "Fato já existia", r.added);
  $("#newFact").value = ""; loadMemory(); loadState();
}

async function clearMemory() {
  if (!confirm("Apagar todos os turnos do histórico?")) return;
  await api("/api/memory/clear", {method:"POST"}); toast("Histórico apagado"); loadMemory(); loadState();
}

async function clearSummary() {
  if (!confirm("Apagar o resumo de conversas antigas?")) return;
  await api("/api/summary/clear", {method:"POST"}); toast("Resumo apagado"); loadMemory();
}

async function loadLogs() {
  const l = await api("/api/logs?lines=200");
  $("#logsBox").textContent = l.lines.length
    ? l.lines.map(x => JSON.stringify(x)).join("\\n")
    : "(sem eventos hoje ainda)";
}

loadState();
setInterval(loadState, 15000);
</script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
def index():
    return _HTML
