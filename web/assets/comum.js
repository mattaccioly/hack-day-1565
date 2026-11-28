// Já Chego — funções comuns às duas telas. Tudo vem das APIs reais do time (mesmo endereço).
const API = new URLSearchParams(location.search).get("api") || "";
const $ = s => document.querySelector(s);

async function api(caminho, opt = {}) {
  const r = await fetch(API + caminho, {
    method: opt.method || "GET",
    headers: opt.body ? { "content-type": "application/json" } : undefined,
    body: opt.body ? JSON.stringify(opt.body) : undefined,
  });
  if (!r.ok) {
    let det = r.status;
    try { const j = await r.json(); det = typeof j.detail === "string" ? j.detail : r.status; } catch (_) {}
    throw new Error(det);
  }
  return r.json();
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// horário do Rio (UTC-3) a partir de ISO UTC
function hhmm(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d)) return "";
  return d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", timeZone: "America/Sao_Paulo" });
}

function letreiro(num, destino) {
  const dest = String(destino || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase();
  return `<span class="letreiro"><span class="num">${esc(num)}</span>${dest ? `<span class="dest">${esc(dest)}</span>` : ""}</span>`;
}

const STATUS = {
  livre: ["st-ok", "No horário"], moderado: ["st-atrasando", "Atrasando"], lento: ["st-atrasado", "Lento"],
  engarrafado: ["st-atrasado", "Engarrafado"], sem_referencia: ["st-nao-saiu", "Previsão pelo horário"],
};
function statusTransito(s) { const [c, t] = STATUS[s] || STATUS.sem_referencia; return `<span class="status ${c}">${t}</span>`; }
function statusTxt(s) { return (STATUS[s] || STATUS.sem_referencia)[1].toLowerCase(); }

const TIPOS = { atraso: "atraso", viagem_nao_saiu: "viagem não saiu", desvio: "desvio de trajeto", comboio: "ônibus juntos", buraco: "intervalo longo" };
function rotuloTipo(t) { return TIPOS[t] || t || ""; }

function guardado(chave) { try { return JSON.parse(localStorage.getItem(chave)); } catch (_) { return null; } }
function guardar(chave, v) { try { localStorage.setItem(chave, JSON.stringify(v)); } catch (_) {} }

function aviso(txt) {
  const t = document.createElement("div");
  t.className = "toast"; t.textContent = txt; document.body.appendChild(t);
  setTimeout(() => t.remove(), 2800);
}

// relógio simulado (replay) ou ao vivo, sempre visível
async function relogioTopo(el) {
  try {
    const r = await api("/relogio");
    const sim = r.fonte && r.fonte !== "ao_vivo";
    el.innerHTML = `<b style="color:var(--azul);font-size:15px">${esc(r.agora_rio)}</b><br>${sim ? `<span class="simulado">SIMULADO</span> replay ${esc(r.fonte)}` : "ao vivo"}`;
    return r;
  } catch (_) { el.textContent = ""; return null; }
}
