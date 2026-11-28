// Teste rapido dos modulos geo com os dados da persona Ana.
// Rodar: node web/src/geo/teste.mjs
// Na primeira execucao com rede, grava os mocks em web/public/mock/geo/.

import { writeFile, mkdir, access } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { buscarEndereco, enderecoDoPonto } from './buscaEndereco.js';
import { rotaAPe } from './caminhada.js';
import { camadasDaViagem, limitesDoMapa } from './mapa.js';

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const PASTA_MOCK = path.join(AQUI, '..', '..', 'public', 'mock', 'geo');

// Dados da Ana
const PRACA_SECA = { lat: -22.8965, lon: -43.3522 };
const PONTO_EMBARQUE = { lat: -22.8951, lon: -43.3512, nome: 'Ponto Praca Seca (sentido Centro)' };
const PONTO_DESEMBARQUE = { lat: -22.9035, lon: -43.1909, nome: 'Central do Brasil' };
const DESTINO = { lat: -22.9061, lon: -43.1875, nome: 'Trabalho da Ana (Centro)' };

async function existe(arq) {
  try { await access(arq); return true; } catch { return false; }
}

async function gravarMock(nome, dados) {
  await mkdir(PASTA_MOCK, { recursive: true });
  const arq = path.join(PASTA_MOCK, nome + '.json');
  if (await existe(arq)) return 'mock ja existia';
  await writeFile(arq, JSON.stringify(dados, null, 2), 'utf8');
  return 'mock gravado';
}

async function main() {
  // 1) Busca de endereco
  let notaBusca = '';
  try {
    const a = await buscarEndereco('Praca Seca');
    const b = await buscarEndereco('Central do Brasil');
    const okA = a.length > 0, okB = b.length > 0;
    if (okA) notaBusca += ' ' + (await gravarMock('busca-praca-seca', a));
    if (okB) await gravarMock('busca-central-do-brasil', b);
    console.log(`[busca]      ${okA && okB ? 'OK' : 'PLANO B'} - "Praca Seca": ${a.length} resultado(s)`
      + `${a[0] ? ' | 1o: ' + a[0].nome.slice(0, 60) : ''}`
      + ` | "Central do Brasil": ${b.length}.${notaBusca}`);
  } catch (e) {
    console.log('[busca]      FALHOU - ' + e.message);
  }

  // 1b) Reverse
  try {
    const r = await enderecoDoPonto(PRACA_SECA.lat, PRACA_SECA.lon);
    console.log('[reverso]    OK - ' + r.nome.slice(0, 70));
  } catch (e) {
    console.log('[reverso]    PLANO B - ' + e.message);
  }

  // 2) Caminhada a pe (ida: casa -> ponto; volta: ponto de descida -> destino)
  const ida = await rotaAPe(PRACA_SECA, PONTO_EMBARQUE, { mock: 'caminhada-ida-ana' });
  if (ida.fonte === 'osm') await gravarMock('caminhada-ida-ana', ida);
  console.log(`[caminhada]  ${ida.fonte === 'osm' ? 'OK (osm)' : 'PLANO B (' + ida.fonte + ')'}`
    + ` - ida ${ida.distancia_m} m / ${ida.duracao_min} min / ${ida.passos.length} passo(s)`
    + ` | 1o: ${ida.passos[0].instrucao_pt}`);

  const volta = await rotaAPe(PONTO_DESEMBARQUE, DESTINO, { mock: 'caminhada-volta-ana' });
  if (volta.fonte === 'osm') await gravarMock('caminhada-volta-ana', volta);
  console.log(`[caminhada2] ${volta.fonte === 'osm' ? 'OK (osm)' : 'PLANO B (' + volta.fonte + ')'}`
    + ` - volta ${volta.distancia_m} m / ${volta.duracao_min} min / ${volta.passos.length} passo(s)`);

  // 3) Camadas do mapa
  const fc = camadasDaViagem({
    caminhadaIda: ida,
    caminhadaVolta: volta,
    tracadoLinha: [[-22.8951, -43.3512], [-22.9000, -43.3000], [-22.9035, -43.1909]],
    veiculos: [{ id_veiculo: 'B12345', lat: -22.8970, lon: -43.3400 }],
    embarque: PONTO_EMBARQUE,
    desembarque: PONTO_DESEMBARQUE,
  });
  const lim = limitesDoMapa(fc);
  const tipos = fc.features.map((f) => f.properties.tipo).join(',');
  console.log(`[mapa]       OK - ${fc.features.length} feicoes [${tipos}]`
    + ` | limites ${JSON.stringify(lim.map((p) => p.map((n) => Number(n.toFixed(4)))))}`);
}

main().catch((e) => { console.error('ERRO GERAL', e); process.exit(1); });
