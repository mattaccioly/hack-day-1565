// Rota a pe (OSRM, perfil a pe) com plano B em linha reta.

import {
  ROTA_A_PE_URL, VELOCIDADE_A_PE_MS, FOLGA_A_PE, buscarComTimeout, lerMock,
} from './config.js';

const RAIO_TERRA_M = 6371000;

export function distanciaEmLinhaReta(a, b) {
  const rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad;
  const dLon = (b.lon - a.lon) * rad;
  const m = Math.sin(dLat / 2) ** 2
    + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * RAIO_TERRA_M * Math.asin(Math.sqrt(m));
}

// Manobras do OSRM -> portugues simples.
function instrucaoEmPortugues(passo, ehUltimo) {
  const rua = passo.name && passo.name.trim() ? passo.name.trim() : 'a via';
  const m = passo.maneuver || {};
  const tipo = m.type || '';
  const mod = m.modifier || '';
  if (ehUltimo || tipo === 'arrive') return 'Chegou ao destino';
  if (tipo === 'depart') return 'Siga em frente pela ' + rua;
  if (tipo === 'roundabout' || tipo === 'rotary') return 'Entre na rotatoria e saia na ' + rua;
  if (mod.includes('left')) {
    if (mod.includes('slight')) return 'Mantenha-se a esquerda na ' + rua;
    if (mod.includes('sharp')) return 'Vire bem a esquerda na ' + rua;
    return 'Vire a esquerda na ' + rua;
  }
  if (mod.includes('right')) {
    if (mod.includes('slight')) return 'Mantenha-se a direita na ' + rua;
    if (mod.includes('sharp')) return 'Vire bem a direita na ' + rua;
    return 'Vire a direita na ' + rua;
  }
  if (mod === 'uturn') return 'Faca o retorno e siga pela ' + rua;
  return 'Siga em frente pela ' + rua;
}

export function caminhadaEmLinhaReta(origem, destino) {
  const d = distanciaEmLinhaReta(origem, destino);
  const seg = (d / VELOCIDADE_A_PE_MS) * FOLGA_A_PE;
  return {
    distancia_m: Math.round(d),
    duracao_min: Math.max(1, Math.round(seg / 60)),
    geojson: {
      type: 'LineString',
      coordinates: [[origem.lon, origem.lat], [destino.lon, destino.lat]],
    },
    passos: [{
      instrucao_pt: 'Caminhe ' + Math.round(d) + ' m ate o destino',
      distancia_m: Math.round(d),
    }],
    fonte: 'linha_reta',
  };
}

/**
 * rotaAPe(origem, destino, opcao) -> {distancia_m, duracao_min, geojson, passos, fonte}
 * opcao = { modo: 'real'|'mock', mock: 'nome-do-arquivo-em-public/mock/geo' }
 */
export async function rotaAPe(origem, destino, opcao = {}) {
  const modo = opcao.modo || 'real';

  if (modo === 'real') {
    try {
      const coords = origem.lon + ',' + origem.lat + ';' + destino.lon + ',' + destino.lat;
      const url = ROTA_A_PE_URL + '/route/v1/foot/' + coords
        + '?overview=full&geometries=geojson&steps=true';
      const r = await buscarComTimeout(url);
      const rota = r && r.routes && r.routes[0];
      if (!rota) throw new Error('sem rota');
      const brutos = (rota.legs && rota.legs[0] && rota.legs[0].steps) || [];
      const passos = brutos.map((p, i) => ({
        instrucao_pt: instrucaoEmPortugues(p, i === brutos.length - 1),
        distancia_m: Math.round(p.distance || 0),
      }));
      if (!passos.length) passos.push({ instrucao_pt: 'Chegou ao destino', distancia_m: 0 });
      return {
        distancia_m: Math.round(rota.distance),
        duracao_min: Math.max(1, Math.round(rota.duration / 60)),
        geojson: rota.geometry,
        passos,
        fonte: 'osm',
      };
    } catch (_) { /* cai no mock, depois no plano B */ }
  }

  if (opcao.mock) {
    try { return await lerMock(opcao.mock); } catch (_) { /* plano B */ }
  }

  return caminhadaEmLinhaReta(origem, destino);
}
