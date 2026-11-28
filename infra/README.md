# Deploy público no Railway (`infra/`)

O serviço FastAPI (`monitor_rt.api:app`) é empacotado em `infra/Dockerfile` com:
- Python 3.11;
- checkout automático de fallback do submódulo `builders-day-rio` quando ausente;
- pré-aquecimento do cache GTFS (`gtfs_rt_v2.pkl`) e histórico (`perfil_hist_v2.pkl`) durante o build;
- suporte automático a `triagem/requirements.txt`, `passageiro/requirements.txt` e `anthropic` para os merges das frentes 2 e 3.

## Passo a passo no Railway (acompanhando a branch `main`)

1. No painel do Railway: **New Project → Deploy from GitHub Repo** → selecionar `mattaccioly/hack-day-1565`.
2. Em **Settings → Build / Config-as-code**:
   - **Config File Path:** `infra/railway.toml` *(ou **Dockerfile Path:** `infra/Dockerfile`)*.
3. Em **Variables**, configurar:
   - `FOGO_CRUZADO_EMAIL`
   - `FOGO_CRUZADO_PASSWORD`
   - `ANTHROPIC_API_KEY` *(quando as frentes 2 e 3 entrarem)*
   - *(Opcional)* `RELOGIO_INTERVALO_S=4` (segundos reais por minuto simulado no modo `play`)
4. Em **Settings → Networking**, clicar em **Generate Domain** para expor a URL `https://<servico>.up.railway.app`.
5. Validar:
   ```bash
   curl https://<servico>.up.railway.app/health
   curl https://<servico>.up.railway.app/relogio
   curl https://<servico>.up.railway.app/rt/contexto/rio
   ```
