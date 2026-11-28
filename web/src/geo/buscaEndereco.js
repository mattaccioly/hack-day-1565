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

function expandirLogradouro(s) {
  return String(s || '')
    .trim()
    .replace(/^av\.?\s+/i, 'Avenida ')
    .replace(/^r\.?\s+/i, 'Rua ')
    .replace(/^est\.?\s+/i, 'Estrada ')
    .replace(/^trav\.?\s+/i, 'Travessa ')
    .replace(/^p[cç]a?\.?\s+/i, 'Praça ');
}

function extrairRuaENumero(texto) {
  const limpo = String(texto || '').trim();
  const m = limpo.match(/^(.+?)[,\s]+(?:n[º°.]?\s*)?(\d{1,5}[a-z]?)(?:\s*[-,].*)?$/i);
  if (!m) return null;
  const rua = expandirLogradouro(m[1].replace(/[,\s]+$/, ''));
  if (rua.length < 3 || /^\d+$/.test(rua)) return null;
  return { rua, numero: m[2] };
}

function formatarItem(r) {
  const addr = r.address || {};
  const bairro = addr.suburb || addr.neighbourhood || addr.quarter || addr.city_district || '';
  const via = addr.road || addr.pedestrian || addr.square || '';
  const titulo = via
    ? (addr.house_number ? `${via}, ${addr.house_number}` : via)
    : String(r.display_name || '').split(',')[0].trim();
  return {
    nome: r.display_name,
    titulo,
    bairro,
    lat: Number(r.lat),
    lon: Number(r.lon),
  };
}

async function consultarNominatim(paramsObj) {
  return naFila(async () => {
    const p = new URLSearchParams({
      format: 'jsonv2', limit: '5', countrycodes: 'br',
      viewbox: VIEWBOX, bounded: '1', addressdetails: '1', 'accept-language': 'pt-BR',
      ...paramsObj,
    });
    if (EMAIL_CONTATO) p.set('email', EMAIL_CONTATO);
    const bruto = await buscarComTimeout(NOMINATIM_URL + '/search?' + p);
    return (bruto || []).slice(0, 5).map(formatarItem);
  });
}

/**
 * buscarEndereco(texto, opcao) -> [{nome, titulo, bairro, lat, lon}] (ate 5, so no Rio)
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
      const parsed = extrairRuaENumero(texto);
      if (parsed) {
        // Busca estruturada preserva o numero da porta ("Av Ayrton Senna, 2500").
        resultado = await consultarNominatim({
          street: `${parsed.numero} ${parsed.rua}`,
          city: 'Rio de Janeiro',
          state: 'Rio de Janeiro',
        });
      }
      if (!resultado || !resultado.length) {
        resultado = await consultarNominatim({ q: texto });
      }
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
