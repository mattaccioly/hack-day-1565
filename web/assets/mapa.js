// Já Chego — mapa comum às duas telas (Leaflet + CartoDB Positron, combina com o tema claro da marca).
// Depende de Leaflet (window.L) e de comum.js (api, esc).
const RIO_CENTRO = [-22.9068, -43.3];
const COR_TIPO = { critico: "#C2410C", desvio: "#7C3AED", buraco: "#C2410C", atraso: "#A15C00", viagem_nao_saiu: "#6B7785", comboio: "#0E7490" };

function criarMapa(el, opt = {}) {
  const m = L.map(el, { zoomControl: false, attributionControl: true, ...opt }).setView(opt.centro || RIO_CENTRO, opt.zoom || 12);
  // base cinza-clara sem chave (Esri) + camada de nomes de ruas e bairros por cima
  const esri = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/";
  L.tileLayer(esri + "World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 19, maxNativeZoom: 16, attribution: "Mapa &copy; Esri, HERE, Garmin, &copy; colaboradores do OpenStreetMap",
  }).addTo(m);
  L.tileLayer(esri + "World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxZoom: 19, maxNativeZoom: 16, pane: "overlayPane", opacity: .9 }).addTo(m);
  L.control.zoom({ position: opt.zoomPos || "topright" }).addTo(m);
  return m;
}

// ônibus: um mini letreiro com o número da linha, apontando para o ponto exato
function iconeOnibus(servico, opt = {}) {
  const cls = ["mk-onibus", opt.destaque ? "destaque" : "", opt.parado ? "parado" : "", opt.fora ? "fora" : ""].join(" ");
  return L.divIcon({ className: "", html: `<div class="${cls}"><span>${esc(servico)}</span></div>`, iconSize: [0, 0], iconAnchor: [0, 0] });
}
function iconePino(cor, rotulo = "") {
  return L.divIcon({ className: "", html: `<div class="mk-pino" style="--c:${cor}"><span>${esc(rotulo)}</span></div>`, iconSize: [0, 0], iconAnchor: [0, 0] });
}
function iconePonto(tipo = "") {
  return L.divIcon({ className: "", html: `<div class="mk-ponto ${tipo}"></div>`, iconSize: [0, 0], iconAnchor: [0, 0] });
}
function iconeVoce() {
  return L.divIcon({ className: "", html: `<div class="mk-voce"></div>`, iconSize: [0, 0], iconAnchor: [0, 0] });
}

// cache curto da linha: /rt/linha/{servico}?incluir_tracado=true (traçado, paradas, veículos e eventos)
const _linhas = {};
async function dadosLinha(servico, forcar) {
  const c = _linhas[servico];
  if (!forcar && c && Date.now() - c.t < 15000) return c.d;
  const d = await api(`/rt/linha/${encodeURIComponent(servico)}?incluir_tracado=true`);
  _linhas[servico] = { t: Date.now(), d };
  return d;
}

// desenha traçado(s) e ônibus de uma linha numa camada. opt.shape: realça o sentido; opt.paradas: pontinhos das paradas
function desenharLinha(camada, d, opt = {}) {
  const limites = [];
  (d.sentidos || []).forEach(s => {
    const forte = !opt.shape || s.shape_id === opt.shape;
    if (s.tracado_latlon?.length) {
      const pl = L.polyline(s.tracado_latlon, { color: opt.cor || "#004B87", weight: forte ? 5 : 3, opacity: forte ? .85 : .25, lineJoin: "round" }).addTo(camada);
      if (forte) limites.push(pl.getBounds());
    }
    if (forte && opt.paradas) (s.paradas || []).forEach(p => L.circleMarker([p.lat, p.lon], { radius: 3, color: "#004B87", weight: 1.5, fillColor: "#fff", fillOpacity: 1 }).bindTooltip(esc(p.stop_name)).addTo(camada));
    if (opt.veiculos !== false) (s.veiculos || []).forEach(v => {
      if (v.lat == null) return;
      const prox = (v.proximas_paradas || [])[0];
      const mk = L.marker([v.lat, v.lon], { icon: iconeOnibus(d.servico, { destaque: opt.veiculo === v.id_veiculo, parado: v.tempo_parado_s > 120, fora: v.fora_do_tracado }), zIndexOffset: opt.veiculo === v.id_veiculo ? 1000 : 0 })
        .bindPopup(`<b>${esc(d.servico)} → ${esc(v.destino || s.destino || "")}</b><br><span class="sub">${esc(v.id_veiculo)} · ${Math.round(v.vel_efetiva_kmh ?? v.velocidade_api_kmh ?? 0)} km/h${v.tempo_parado_s > 120 ? ` · parado há ${Math.round(v.tempo_parado_s / 60)} min` : ""}${v.fora_do_tracado ? " · fora do trajeto" : ""}</span>${prox ? `<br>Próxima parada: ${esc(prox.stop_name)} em ${Math.max(0, Math.round(prox.eta_min))} min` : ""}`)
        .addTo(camada);
      mk._idVeiculo = v.id_veiculo;
    });
  });
  return limites.reduce((a, b) => (a ? a.extend(b) : L.latLngBounds(b.getSouthWest(), b.getNorthEast())), null);
}

// acha um veículo ou parada da linha pelos dados de /rt/linha
function acharVeiculo(d, id) { for (const s of d.sentidos || []) for (const v of s.veiculos || []) if (v.id_veiculo === id) return v; return null; }
function acharParada(d, stopId) { for (const s of d.sentidos || []) for (const p of s.paradas || []) if (p.stop_id === stopId) return p; return null; }
function sentidoComParada(d, stopId) { return (d.sentidos || []).find(s => (s.paradas || []).some(p => p.stop_id === stopId)); }

// marcadores estilo Moovit com paleta oficial Já Chego
function iconeOrigemMoovit() {
  return L.divIcon({
    className: "",
    html: `<div class="mk-orig-mv" aria-label="Origem"></div>`,
    iconSize: [0, 0], iconAnchor: [0, 0],
  });
}
function iconeDestinoCheck() {
  return L.divIcon({
    className: "",
    html: `<div class="mk-dest-mv" aria-label="Destino"><span>✓</span></div>`,
    iconSize: [0, 0], iconAnchor: [0, 0],
  });
}
function iconeParadaBadge(modo = "onibus", tipo = "embarque") {
  const txt = tipo === "baldeacao" ? "⇄" : (modo === "brt" ? "BRT" : "🚌");
  const cls = ["mk-badge-mv", tipo, modo === "brt" ? "brt" : ""].filter(Boolean).join(" ");
  return L.divIcon({
    className: "",
    html: `<div class="${cls}"><span>${txt}</span></div>`,
    iconSize: [0, 0], iconAnchor: [0, 0],
  });
}

// recorta o traçado [lat, lon][] entre o embarque e o desembarque para destacar o trecho exato da viagem
function recortarTrecho(tracado, emb, des) {
  if (!Array.isArray(tracado) || tracado.length < 2 || !emb || !des) return tracado || [];
  const dist2 = (p, q) => { const dy = p[0] - q.lat, dx = p[1] - q.lon; return dx * dx + dy * dy; };
  let iEmb = 0, dEmb = Infinity;
  for (let i = 0; i < tracado.length; i++) {
    const d = dist2(tracado[i], emb);
    if (d < dEmb) { dEmb = d; iEmb = i; }
  }
  let iDes = tracado.length - 1, dDes = Infinity;
  for (let i = iEmb; i < tracado.length; i++) {
    const d = dist2(tracado[i], des);
    if (d < dDes) { dDes = d; iDes = i; }
  }
  if (iDes <= iEmb) return tracado;
  return [[emb.lat, emb.lon], ...tracado.slice(iEmb, iDes + 1), [des.lat, des.lon]];
}
