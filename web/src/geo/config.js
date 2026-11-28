// Configuracao central dos servicos geograficos (sem chave de API).
// Tudo que e URL ou limite mora aqui.

export const NOMINATIM_URL = 'https://nominatim.openstreetmap.org';
export const ROTA_A_PE_URL = 'https://routing.openstreetmap.de/routed-foot';

// Caixa do municipio do Rio de Janeiro: oeste,norte,leste,sul (formato Nominatim).
export const VIEWBOX = '-43.80,-22.75,-43.09,-23.08';

// Identificacao do app para os servicos gratuitos (Nominatim pede).
// Preencher antes da demo, se possivel: ex. 'equipe1565@exemplo.com'
export let EMAIL_CONTATO = '';
export function definirEmailContato(email) { EMAIL_CONTATO = email || ''; }

export const VELOCIDADE_A_PE_MS = 1.2;   // m/s
export const FOLGA_A_PE = 1.2;           // 20% de folga no plano B
export const TIMEOUT_MS = 6000;
export const INTERVALO_NOMINATIM_MS = 1000; // 1 consulta/s
export const ATRASO_DIGITACAO_MS = 1000;    // debounce

export const USER_AGENT = 'app-passageiro-1565/0.1 (hackathon Prefeitura do Rio)';
export const CAMINHO_MOCK = '/mock/geo';

// fetch com timeout, usado por todos os modulos.
export async function buscarComTimeout(url, opcoes = {}) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), opcoes.timeout || TIMEOUT_MS);
  try {
    const cabecalhos = { ...(opcoes.headers || {}) };
    // No navegador o User-Agent e proibido; no Node ajuda a nao ser bloqueado.
    if (typeof window === 'undefined') cabecalhos['User-Agent'] = USER_AGENT;
    const r = await fetch(url, { ...opcoes, headers: cabecalhos, signal: ctrl.signal });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return await r.json();
  } finally {
    clearTimeout(t);
  }
}

// Le um mock tanto no navegador (/mock/geo/...) quanto no Node (arquivo local).
export async function lerMock(nome) {
  if (typeof window !== 'undefined') {
    const r = await fetch(`${CAMINHO_MOCK}/${nome}.json`);
    if (!r.ok) throw new Error('mock ausente: ' + nome);
    return await r.json();
  }
  const { readFile } = await import('node:fs/promises');
  const { fileURLToPath } = await import('node:url');
  const path = await import('node:path');
  const aqui = path.dirname(fileURLToPath(import.meta.url));
  const arq = path.join(aqui, '..', '..', 'public', 'mock', 'geo', nome + '.json');
  return JSON.parse(await readFile(arq, 'utf8'));
}
