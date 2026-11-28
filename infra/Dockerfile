FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATA_DIR=/app/builders-day-rio/mobilidade \
    PORT=8001

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependências base + compatibilidade automática com frentes 2 (triagem) e 3 (passageiro)
COPY monitor_rt/requirements.txt ./monitor_rt/requirements.txt
RUN pip install --no-cache-dir -r monitor_rt/requirements.txt \
    && pip install --no-cache-dir anthropic

COPY . .

RUN if [ -f modelagem/requirements.txt ]; then pip install --no-cache-dir -r modelagem/requirements.txt; fi \
    && if [ -f triagem/requirements.txt ]; then pip install --no-cache-dir -r triagem/requirements.txt; fi \
    && if [ -f passageiro/requirements.txt ]; then pip install --no-cache-dir -r passageiro/requirements.txt; fi

# Garante os dados do submódulo builders-day-rio caso o provedor não faça checkout recursivo
RUN if [ ! -f "$DATA_DIR/referencias/gtfs_schedule.zip" ]; then \
      rm -rf /app/builders-day-rio && \
      git clone --depth 1 https://github.com/mattaccioly/builders-day-rio.git /app/builders-day-rio; \
    fi

# Pré-aquece o cache do GTFS, do perfil histórico e do Previsor (modelagem/cache/gtfs.pkl) no build
RUN python -c "from monitor_rt.api import get_rede; r = get_rede(); print('Cache pronto:', len(r.servicos_info), 'linhas,', len(r.med_trecho), 'trechos')" \
    && python -c "from modelagem.preve import previsor; p = previsor(); print('Previsor pronto:', p.nome if p else None, p.versao if p else None)" \
    && rm -f /app/builders-day-rio/mobilidade/historico/gps-*.jsonl.xz

RUN chmod +x /app/infra/start.sh

EXPOSE 8001

CMD ["sh", "/app/infra/start.sh"]
