// Busca de endereco (geocodificacao) via Nominatim, limitada ao municipio do Rio.
// Regras do servico gratuito: 1 consulta/s e identificacao do app.

import {
  NOMINATIM_URL, VIEWBOX, EMAIL_CONTATO, INTERVALO_NOMINATIM_MS,
  ATRASO_DIGITACAO_MS, buscarComTimeout, lerMock,
} from './config.js';

const cache = new Map();          // texto normalizado -> resultado
const cacheReverso = new Map();   // "lat,lon" -> {nome}

// Fila simples: garante 1 consulta por segundo para o Nominatim.
let ultima = Promise.resolve();
let ultimoInstante = 0;
function naFila(tarefa) {
  const proxima = ultima.then(async () => {
    const espera = INTERVALO_NOMINATIM_MS - (Date.now() - ultimoInstante);
    if (espera > 0) await new Promise((r) => setTimeout(r, espera));
    ultimoInstante = Date.now();
    return tarefa();
  });
  ultima = proxima.catch(() => {});
  return proxima;
}

// minusculas, sem acento, sem espaco duplo
function normalizar(texto) {
  return String(texto || '')
    .normalize('NFD').replace(/[̀-ͯ]/g, '')
    .trim().toLowerCase().replace(/\s+/g, ' ');
}

function nomeMock(texto) {
  const t = normalizar(texto);
  if (t.includes('praca seca')) return 'busca-praca-seca';
  if (t.includes('central')) return 'busca-central-do-brasil';
  return null;
}

/**
 * buscarEndereco(texto, opcao) -> [{nome, lat, lon}] (ate 5, so no Rio)
 * opcao = { modo: 'real' | 'mock' }
 */
export async function buscarEndereco(texto, opcao = {}) {
  const chave = normalizar(texto);
  if (!chave) return [];
  if (cache.has(chave)) return cache.get(chave);

  const modo = opcao.modo || 'real';
  let resultado = null;

  if (modo === 'real') {
    try {
      resultado = await naFila(async () => {
        const p = new URLSearchParams({
          q: texto, format: 'jsonv2', limit: '5', countrycodes: 'br',
          viewbox: VIEWBOX, bounded: '1', 'accept-language': 'pt-BR',
        });
        if (EMAIL_CONTATO) p.set('email', EMAIL_CONTATO);
        const bruto = await buscarComTimeout(NOMINATIM_URL + '/search?' + p);
        return (bruto || []).slice(0, 5).map((r) => ({
          nome: r.display_name, lat: Number(r.lat), lon: Number(r.lon),
        }));
      });
    } catch (_) { resultado = null; }
  }

  if (!resultado || !resultado.length) {
    const arq = nomeMock(texto);
    if (!arq) return resultado || [];
    try { resultado = await lerMock(arq); } catch (_) { return []; }
  }

  cache.set(chave, resultado);
  return resultado;
}

/** enderecoDoPonto(lat, lon, opcao) -> {nome} (reverse) */
export async function enderecoDoPonto(lat, lon, opcao = {}) {
  const chave = Number(lat).toFixed(5) + ',' + Number(lon).toFixed(5);
  if (cacheReverso.has(chave)) return cacheReverso.get(chave);

  let r = null;
  if ((opcao.modo || 'real') === 'real') {
    try {
      r = await naFila(async () => {
        const p = new URLSearchParams({
          lat: String(lat), lon: String(lon), format: 'jsonv2', zoom: '18',
          'accept-language': 'pt-BR',
        });
        if (EMAIL_CONTATO) p.set('email', EMAIL_CONTATO);
        const bruto = await buscarComTimeout(NOMINATIM_URL + '/reverse?' + p);
        return bruto && bruto.display_name ? { nome: bruto.display_name } : null;
      });
    } catch (_) { r = null; }
  }
  // Plano B: devolve a coordenada como nome, para a tela nunca ficar vazia.
  if (!r) r = { nome: Number(lat).toFixed(5) + ', ' + Number(lon).toFixed(5) };
  cacheReverso.set(chave, r);
  return r;
}

/**
 * criarBuscaComAtraso(callback) -> funcao(texto)
 * Espera 1 s depois da ultima tecla e entao chama callback(resultados, texto).
 */
export function criarBuscaComAtraso(callback, opcao = {}) {
  let timer = null;
  let ultimoTexto = '';
  return function digitou(texto) {
    ultimoTexto = texto;
    if (timer) clearTimeout(timer);
    timer = setTimeout(async () => {
      const alvo = ultimoTexto;
      const r = await buscarEndereco(alvo, opcao);
      if (alvo === ultimoTexto) callback(r, alvo);
    }, opcao.atrasoMs || ATRASO_DIGITACAO_MS);
  };
}
