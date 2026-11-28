// Já Chego — onde estão as APIs quando as telas são servidas fora do backend (ex.: Vercel).
// Servido pelo próprio backend (Railway ou uvicorn local), as APIs estão no mesmo endereço e isto é ignorado.
// Troque pelo domínio público do backend antes do deploy (sem barra no fim).
window.JACHEGO_API = "https://monitor-rt-production.up.railway.app";
