// Dados prontos para o mapa. Nao desenha nada e NAO importa Leaflet.
// Cada feicao leva "tipo" e "estilo" nas propriedades.

const CORES = {
  caminhada: '#6b7280',   // cinza tracejado
  linha: '#2563eb',       // azul
  veiculo: '#16a34a',     // verde
  embarque: '#f59e0b',    // ambar
  desembarque: '#dc2626', // vermelho
};

function estiloDe(tipo) {
  switch (tipo) {
    case 'caminhada':
      return { cor: CORES.caminhada, espessura: 4, tracejado: '6 8', opacidade: 0.9 };
    case 'linha':
      return { cor: CORES.linha, espessura: 5, tracejado: null, opacidade: 0.9 };
    case 'veiculo':
      return { cor: CORES.veiculo, raio: 8, preenchido: true, opacidade: 1 };
    case 'embarque':
      return { cor: CORES.embarque, raio: 7, preenchido: true, opacidade: 1 };
    case 'desembarque':
      return { cor: CORES.desembarque, raio: 7, preenchido: true, opacidade: 1 };
    default:
      return { cor: '#111827', espessura: 3, tracejado: null, opacidade: 0.8 };
  }
}

function linha(geojson, tipo, rotulo) {
  if (!geojson || !geojson.coordinates || !geojson.coordinates.length) return null;
  return {
    type: 'Feature',
    geometry: geojson,
    properties: { tipo, rotulo: rotulo || tipo, estilo: estiloDe(tipo) },
  };
}

function ponto(p, tipo, rotulo) {
  if (!p || p.lat == null || p.lon == null) return null;
  return {
    type: 'Feature',
    geometry: { type: 'Point', coordinates: [Number(p.lon), Number(p.lat)] },
    properties: {
      tipo,
      rotulo: rotulo || p.nome || tipo,
      id_veiculo: p.id_veiculo,
      estilo: estiloDe(tipo),
    },
  };
}

/**
 * camadasDaViagem({caminhadaIda, caminhadaVolta, tracadoLinha, veiculos, embarque, desembarque})
 * tracadoLinha: [[lat, lon], ...]  (ordem do GTFS/shape)
 * -> FeatureCollection GeoJSON
 */
export function camadasDaViagem(dados = {}) {
  const {
    caminhadaIda, caminhadaVolta, tracadoLinha, veiculos,
    embarque, desembarque,
  } = dados;

  const feicoes = [];

  if (caminhadaIda) {
    feicoes.push(linha(caminhadaIda.geojson, 'caminhada', 'Caminhada ate o ponto'));
  }
  if (caminhadaVolta) {
    feicoes.push(linha(caminhadaVolta.geojson, 'caminhada', 'Caminhada ate o destino'));
  }
  if (Array.isArray(tracadoLinha) && tracadoLinha.length > 1) {
    feicoes.push(linha(
      { type: 'LineString', coordinates: tracadoLinha.map(([lat, lon]) => [lon, lat]) },
      'linha', 'Tracado da linha',
    ));
  }
  if (embarque) feicoes.push(ponto(embarque, 'embarque', embarque.nome || 'Ponto de embarque'));
  if (desembarque) feicoes.push(ponto(desembarque, 'desembarque', desembarque.nome || 'Ponto de desembarque'));
  (veiculos || []).forEach((v) => {
    feicoes.push(ponto(v, 'veiculo', v.id_veiculo ? 'Veiculo ' + v.id_veiculo : 'Veiculo'));
  });

  return { type: 'FeatureCollection', features: feicoes.filter(Boolean) };
}

/** limitesDoMapa(fc) -> [[sul, oeste], [norte, leste]] para enquadrar */
export function limitesDoMapa(fc) {
  let sul = 90, norte = -90, oeste = 180, leste = -180;
  let achou = false;

  const ver = (lon, lat) => {
    achou = true;
    if (lat < sul) sul = lat;
    if (lat > norte) norte = lat;
    if (lon < oeste) oeste = lon;
    if (lon > leste) leste = lon;
  };

  ((fc && fc.features) || []).forEach((f) => {
    const g = f.geometry;
    if (!g) return;
    if (g.type === 'Point') ver(g.coordinates[0], g.coordinates[1]);
    else if (g.type === 'LineString') g.coordinates.forEach((c) => ver(c[0], c[1]));
    else if (g.type === 'MultiLineString') g.coordinates.forEach((l) => l.forEach((c) => ver(c[0], c[1])));
  });

  // Sem nada para enquadrar: centro do Rio.
  if (!achou) return [[-23.08, -43.80], [-22.75, -43.09]];

  // Folga minima para nao dar zoom exagerado num unico ponto.
  const folga = 0.002;
  return [[sul - folga, oeste - folga], [norte + folga, leste + folga]];
}

/**
 * estiloLeaflet(feature) -> objeto de estilo para L.geoJSON({ style, pointToLayer })
 * Nao importa Leaflet aqui de proposito.
 */
export function estiloLeaflet(feature) {
  const e = (feature && feature.properties && feature.properties.estilo) || estiloDe();
  const base = { color: e.cor, opacity: e.opacidade, fillColor: e.cor, fillOpacity: 0.9 };
  if (e.raio) return { ...base, radius: e.raio, weight: 2 };
  return { ...base, weight: e.espessura, dashArray: e.tracejado || null };
}

export const CORES_DO_MAPA = CORES;
