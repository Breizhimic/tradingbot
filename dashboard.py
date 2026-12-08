"""
Dashboard web temps reel.

Une page unique, servie par FastAPI, qui se met a jour en continu via
WebSocket. Elle montre tout ce que fait le bot : news recues, sentiment
analyse, confirmations en cours, ordres passes, positions et P&L.

Acces : http://localhost:8080
"""

import asyncio
import json
import logging
import threading
import time
from collections import deque

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

import config

log = logging.getLogger("dashboard")


# ==========================================================================
# Bus d'evenements
# ==========================================================================

class BusEvenements:
    """
    Collecte les evenements emis par les differents modules du bot
    et les diffuse aux navigateurs connectes.
    """

    def __init__(self):
        self.historique = deque(maxlen=config.MAX_EVENTS_DISPLAY)
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.etat = {"positions": [], "synthese": {}, "stats": {}}
        self._lock = threading.Lock()

    def emettre(self, type_evt: str, donnees: dict | None = None):
        """Appelable depuis n'importe quel thread."""
        evt = {
            "type": type_evt,
            "ts": time.time(),
            "data": donnees or {},
        }
        with self._lock:
            self.historique.append(evt)

        if self.loop and not self.loop.is_closed():
            asyncio.run_coroutine_threadsafe(self._diffuser(evt), self.loop)

    def maj_etat(self, positions: list, synthese: dict, stats: dict):
        self.etat = {"positions": positions, "synthese": synthese, "stats": stats}
        if self.loop and not self.loop.is_closed():
            asyncio.run_coroutine_threadsafe(
                self._diffuser({"type": "etat", "ts": time.time(), "data": self.etat}),
                self.loop,
            )

    async def _diffuser(self, evt: dict):
        morts = set()
        for ws in list(self.clients):
            try:
                await ws.send_json(evt)
            except Exception:
                morts.add(ws)
        self.clients -= morts


bus = BusEvenements()


# ==========================================================================
# Application FastAPI
# ==========================================================================

app = FastAPI(title="Bot SBF 120")


@app.on_event("startup")
async def _demarrage():
    bus.loop = asyncio.get_running_loop()


@app.get("/", response_class=HTMLResponse)
async def page():
    return PAGE_HTML


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    bus.clients.add(ws)
    # Envoyer l'historique recent au nouveau client
    for evt in list(bus.historique):
        await ws.send_json(evt)
    await ws.send_json({"type": "etat", "ts": time.time(), "data": bus.etat})
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        bus.clients.discard(ws)


def lancer_dashboard():
    """Demarre le serveur web dans un thread separe."""
    def _run():
        uvicorn.run(
            app,
            host=config.DASHBOARD_HOST,
            port=config.DASHBOARD_PORT,
            log_level="warning",
        )
    t = threading.Thread(target=_run, daemon=True)
    t.start()
    log.info("Dashboard disponible sur http://localhost:%d", config.DASHBOARD_PORT)
    return t


# ==========================================================================
# Page HTML
# ==========================================================================

PAGE_HTML = """
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bot SBF 120</title>
<style>
  :root {
    --bg: #0d1117; --panel: #161b22; --border: #30363d;
    --txt: #e6edf3; --txt2: #8b949e;
    --vert: #3fb950; --rouge: #f85149; --bleu: #58a6ff;
    --orange: #d29922; --violet: #bc8cff;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg); color: var(--txt); font-size: 14px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    padding: 16px;
  }
  header {
    display: flex; align-items: center; justify-content: space-between;
    padding-bottom: 14px; margin-bottom: 16px;
    border-bottom: 1px solid var(--border); flex-wrap: wrap; gap: 12px;
  }
  h1 { font-size: 18px; font-weight: 600; }
  .badge {
    font-size: 11px; padding: 3px 9px; border-radius: 20px;
    background: rgba(63,185,80,.15); color: var(--vert);
    border: 1px solid rgba(63,185,80,.35);
  }
  .badge.off { background: rgba(248,81,73,.15); color: var(--rouge);
               border-color: rgba(248,81,73,.35); }
  .kpis { display: flex; gap: 22px; flex-wrap: wrap; }
  .kpi small { display: block; color: var(--txt2); font-size: 11px;
               text-transform: uppercase; letter-spacing: .5px; }
  .kpi b { font-size: 17px; font-weight: 600; font-variant-numeric: tabular-nums; }

  .grille { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  @media (max-width: 1000px) { .grille { grid-template-columns: 1fr; } }

  .panneau {
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 8px; overflow: hidden;
  }
  .panneau h2 {
    font-size: 12px; font-weight: 600; text-transform: uppercase;
    letter-spacing: .6px; color: var(--txt2);
    padding: 11px 14px; border-bottom: 1px solid var(--border);
  }
  .corps { max-height: 460px; overflow-y: auto; }
  .corps::-webkit-scrollbar { width: 7px; }
  .corps::-webkit-scrollbar-thumb { background: var(--border); border-radius: 4px; }

  .ligne { padding: 9px 14px; border-bottom: 1px solid rgba(48,54,61,.5);
           display: flex; gap: 10px; align-items: flex-start; }
  .ligne:last-child { border-bottom: none; }
  .heure { color: var(--txt2); font-size: 11px; font-variant-numeric: tabular-nums;
           min-width: 52px; padding-top: 1px; }
  .contenu { flex: 1; min-width: 0; }
  .tick { font-weight: 600; color: var(--bleu); }
  .titre { color: var(--txt); line-height: 1.35; word-break: break-word; }
  .meta { color: var(--txt2); font-size: 11px; margin-top: 2px; }

  .tag { display: inline-block; font-size: 10px; padding: 1px 7px;
         border-radius: 10px; font-weight: 600; margin-left: 6px; }
  .tres_positif { background: rgba(63,185,80,.2); color: var(--vert); }
  .positif      { background: rgba(63,185,80,.12); color: var(--vert); }
  .neutre       { background: rgba(139,148,158,.15); color: var(--txt2); }
  .negatif      { background: rgba(248,81,73,.12); color: var(--rouge); }
  .tres_negatif { background: rgba(248,81,73,.2); color: var(--rouge); }

  table { width: 100%; border-collapse: collapse; }
  th { text-align: left; font-size: 10px; text-transform: uppercase;
       color: var(--txt2); padding: 8px 14px; font-weight: 600;
       border-bottom: 1px solid var(--border); letter-spacing: .5px; }
  td { padding: 9px 14px; border-bottom: 1px solid rgba(48,54,61,.5);
       font-variant-numeric: tabular-nums; }
  tr:last-child td { border-bottom: none; }
  .long  { color: var(--vert); font-weight: 600; font-size: 11px; }
  .short { color: var(--violet); font-weight: 600; font-size: 11px; }
  .pos { color: var(--vert); } .neg { color: var(--rouge); }

  .jauge { height: 5px; background: rgba(139,148,158,.18);
           border-radius: 3px; overflow: hidden; margin-top: 5px; width: 90px; }
  .jauge i { display: block; height: 100%; border-radius: 3px; transition: width .4s; }

  .vide { padding: 26px 14px; text-align: center; color: var(--txt2); font-size: 13px; }
  .plein { margin-top: 16px; }
</style>
</head>
<body>

<header>
  <div style="display:flex;align-items:center;gap:10px">
    <h1>Bot SBF 120</h1>
    <span class="badge off" id="statut">Connexion...</span>
    <span class="badge" id="mode" style="display:none"></span>
  </div>
  <div class="kpis">
    <div class="kpi"><small>Capital</small><b id="k-capital">--</b></div>
    <div class="kpi"><small>P&amp;L realise</small><b id="k-realise">--</b></div>
    <div class="kpi"><small>P&amp;L latent</small><b id="k-latent">--</b></div>
    <div class="kpi"><small>Positions</small><b id="k-pos">--</b></div>
    <div class="kpi"><small>Reussite</small><b id="k-reussite">--</b></div>
    <div class="kpi"><small>News analysees</small><b id="k-news">--</b></div>
  </div>
</header>

<div class="grille">
  <div class="panneau">
    <h2>Flux d'actualites et sentiment</h2>
    <div class="corps" id="flux"><div class="vide">En attente d'actualites...</div></div>
  </div>
  <div class="panneau">
    <h2>Decisions et ordres</h2>
    <div class="corps" id="ordres"><div class="vide">Aucune decision pour l'instant</div></div>
  </div>
</div>

<div class="panneau plein">
  <h2>Positions ouvertes</h2>
  <div class="corps" id="positions"><div class="vide">Aucune position ouverte</div></div>
</div>

<div class="panneau plein">
  <h2>Historique des trades</h2>
  <div class="corps" id="historique"><div class="vide">Aucun trade cloture</div></div>
</div>

<script>
const MAX_LIGNES = 60;
let historique = [];

function heure(ts) {
  return new Date(ts * 1000).toLocaleTimeString('fr-FR', {hour12: false});
}
function eur(v) {
  const s = v >= 0 ? '+' : '';
  return s + v.toFixed(2) + ' EUR';
}
function classePnl(v) { return v >= 0 ? 'pos' : 'neg'; }

function ajouter(cible, html) {
  const el = document.getElementById(cible);
  if (el.querySelector('.vide')) el.innerHTML = '';
  el.insertAdjacentHTML('afterbegin', html);
  while (el.children.length > MAX_LIGNES) el.removeChild(el.lastChild);
}

function rendreFlux(e) {
  const d = e.data;
  if (e.type === 'news_recue') {
    ajouter('flux', `
      <div class="ligne">
        <span class="heure">${heure(e.ts)}</span>
        <div class="contenu">
          <span class="tick">${d.ticker}</span>
          <div class="titre">${escape(d.titre)}</div>
          <div class="meta">${escape(d.source)} &middot; analyse en cours...</div>
        </div>
      </div>`);
  }
  else if (e.type === 'sentiment') {
    ajouter('flux', `
      <div class="ligne">
        <span class="heure">${heure(e.ts)}</span>
        <div class="contenu">
          <span class="tick">${d.ticker}</span>
          <span class="tag ${d.niveau}">${d.libelle}</span>
          <div class="titre">${escape(d.titre)}</div>
          <div class="meta">${escape(d.source)} &middot; score ${d.score}
            &middot; confiance ${(d.confiance*100).toFixed(0)}%
            &middot; ${d.duree_ms} ms</div>
        </div>
      </div>`);
  }
  else if (e.type === 'news_doublon') {
    ajouter('flux', `
      <div class="ligne" style="opacity:.45">
        <span class="heure">${heure(e.ts)}</span>
        <div class="contenu">
          <span class="tick">${d.ticker}</span>
          <div class="meta">Doublon filtre &middot; ${escape((d.titre||'').slice(0,70))}</div>
        </div>
      </div>`);
  }
}

function rendreOrdres(e) {
  const d = e.data;
  if (e.type === 'confirmation') {
    const pct = Math.min(100, 100 * d.confirmations / d.requis);
    const couleur = d.sens === 'LONG' ? 'var(--vert)' : 'var(--violet)';
    ajouter('ordres', `
      <div class="ligne">
        <span class="heure">${heure(e.ts)}</span>
        <div class="contenu">
          <span class="tick">${d.ticker}</span>
          <span class="${d.sens.toLowerCase()}">${d.sens}</span>
          <div class="meta">Confirmation ${d.confirmations}/${d.requis}
            &middot; ${escape(d.source)} &middot; score ${d.score_moyen}</div>
          <div class="jauge"><i style="width:${pct}%;background:${couleur}"></i></div>
        </div>
      </div>`);
  }
  else if (e.type === 'decision') {
    const montant = d.montant ? ` &middot; ${d.montant} EUR` : '';
    ajouter('ordres', `
      <div class="ligne" style="background:rgba(88,166,255,.06)">
        <span class="heure">${heure(e.ts)}</span>
        <div class="contenu">
          <span class="tick">${d.ticker}</span>
          <span class="${(d.sens||'').toLowerCase()}">${d.sens}</span>
          <div class="titre">Ordre declenche${montant}</div>
          <div class="meta">${escape(d.libelle || d.raison || '')}
            ${d.sources ? '&middot; ' + d.sources.length + ' sources' : ''}</div>
        </div>
      </div>`);
  }
  else if (e.type === 'position_ouverte') {
    ajouter('ordres', `
      <div class="ligne" style="background:rgba(63,185,80,.07)">
        <span class="heure">${heure(e.ts)}</span>
        <div class="contenu">
          <span class="tick">${d.ticker}</span>
          <span class="${d.sens.toLowerCase()}">${d.sens}</span>
          <div class="titre">Position ouverte : ${d.quantite} x ${d.prix_entree} EUR</div>
          <div class="meta">${escape(d.motif || '')}</div>
        </div>
      </div>`);
  }
  else if (e.type === 'position_fermee') {
    historique.unshift({...d, ts: e.ts});
    rendreHistorique();
    ajouter('ordres', `
      <div class="ligne" style="background:rgba(210,153,34,.07)">
        <span class="heure">${heure(e.ts)}</span>
        <div class="contenu">
          <span class="tick">${d.ticker}</span>
          <div class="titre">Position soldee
            <span class="${classePnl(d.pnl_pct)}">${d.pnl_pct >= 0 ? '+' : ''}${d.pnl_pct}%</span>
          </div>
          <div class="meta">${escape(d.motif_sortie || '')} &middot; ${eur(d.pnl_eur)}</div>
        </div>
      </div>`);
  }
  else if (e.type === 'sortie') {
    const lib = d.type === 'take_profit' ? 'Take profit atteint' : 'Stop loss declenche';
    ajouter('ordres', `
      <div class="ligne">
        <span class="heure">${heure(e.ts)}</span>
        <div class="contenu">
          <span class="tick">${d.ticker}</span>
          <div class="titre">${lib}
            <span class="${classePnl(d.pnl_pct)}">${d.pnl_pct >= 0 ? '+' : ''}${d.pnl_pct}%</span>
          </div>
        </div>
      </div>`);
  }
  else if (e.type === 'refus') {
    ajouter('ordres', `
      <div class="ligne" style="opacity:.55">
        <span class="heure">${heure(e.ts)}</span>
        <div class="contenu">
          <span class="tick">${d.ticker}</span>
          <div class="meta">Ordre non passe : ${escape(d.raison)}</div>
        </div>
      </div>`);
  }
  else if (e.type === 'signal_expire') {
    ajouter('ordres', `
      <div class="ligne" style="opacity:.45">
        <span class="heure">${heure(e.ts)}</span>
        <div class="contenu">
          <span class="tick">${d.ticker}</span>
          <div class="meta">Signal abandonne — confirmation insuffisante
            (${d.confirmations} source(s) recue(s) dans la fenetre)</div>
        </div>
      </div>`);
  }
}

function rendrePositions(positions) {
  const el = document.getElementById('positions');
  if (!positions || positions.length === 0) {
    el.innerHTML = '<div class="vide">Aucune position ouverte</div>';
    return;
  }
  let html = `<table><thead><tr>
    <th>Valeur</th><th>Sens</th><th>Qte</th><th>Entree</th>
    <th>Actuel</th><th>P&amp;L</th><th>Progression</th><th>Ouverte a</th>
  </tr></thead><tbody>`;

  for (const p of positions) {
    const pct = p.pnl_pct;
    const seuil = 3;
    const largeur = Math.min(100, Math.abs(pct) / seuil * 100);
    const couleur = pct >= 0 ? 'var(--vert)' : 'var(--rouge)';
    html += `<tr>
      <td><span class="tick">${p.ticker}</span>
          <div class="meta">${escape(p.nom)}</div></td>
      <td><span class="${p.sens.toLowerCase()}">${p.sens}</span></td>
      <td>${p.quantite}</td>
      <td>${p.prix_entree}</td>
      <td>${p.prix_actuel}</td>
      <td class="${classePnl(pct)}">${pct >= 0 ? '+' : ''}${pct}%
          <div class="meta">${eur(p.pnl_eur)}</div></td>
      <td><div class="jauge"><i style="width:${largeur}%;background:${couleur}"></i></div>
          <div class="meta">seuil ${seuil}%</div></td>
      <td class="meta">${heure(p.ouverte_le)}</td>
    </tr>`;
  }
  el.innerHTML = html + '</tbody></table>';
}

function rendreHistorique() {
  const el = document.getElementById('historique');
  if (historique.length === 0) {
    el.innerHTML = '<div class="vide">Aucun trade cloture</div>';
    return;
  }
  let html = `<table><thead><tr>
    <th>Heure</th><th>Valeur</th><th>Sens</th><th>Entree</th>
    <th>Sortie</th><th>P&amp;L</th><th>Motif</th>
  </tr></thead><tbody>`;
  for (const t of historique.slice(0, 40)) {
    html += `<tr>
      <td class="meta">${heure(t.ts)}</td>
      <td><span class="tick">${t.ticker}</span></td>
      <td><span class="${t.sens.toLowerCase()}">${t.sens}</span></td>
      <td>${t.prix_entree}</td>
      <td>${t.prix_sortie}</td>
      <td class="${classePnl(t.pnl_pct)}">${t.pnl_pct >= 0 ? '+' : ''}${t.pnl_pct}%
          <div class="meta">${eur(t.pnl_eur)}</div></td>
      <td class="meta">${escape(t.motif_sortie || '')}</td>
    </tr>`;
  }
  el.innerHTML = html + '</tbody></table>';
}

function rendreEtat(d) {
  const s = d.synthese || {};
  const st = d.stats || {};
  if (s.capital_total !== undefined)
    document.getElementById('k-capital').textContent = s.capital_total.toFixed(2) + ' EUR';
  if (s.pnl_realise !== undefined) {
    const el = document.getElementById('k-realise');
    el.textContent = eur(s.pnl_realise);
    el.className = classePnl(s.pnl_realise);
  }
  if (s.pnl_latent !== undefined) {
    const el = document.getElementById('k-latent');
    el.textContent = eur(s.pnl_latent);
    el.className = classePnl(s.pnl_latent);
  }
  if (s.positions_ouvertes !== undefined)
    document.getElementById('k-pos').textContent =
      s.positions_ouvertes + ' / ' + s.positions_max;
  if (s.taux_reussite !== undefined)
    document.getElementById('k-reussite').textContent = s.taux_reussite + '%';
  if (st.analysees !== undefined)
    document.getElementById('k-news').textContent = st.analysees;

  rendrePositions(d.positions);
}

function escape(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

// ---- Connexion WebSocket ----
let ws;
function connecter() {
  ws = new WebSocket(`ws://${location.host}/ws`);

  ws.onopen = () => {
    const b = document.getElementById('statut');
    b.textContent = 'En ligne'; b.className = 'badge';
  };
  ws.onclose = () => {
    const b = document.getElementById('statut');
    b.textContent = 'Deconnecte'; b.className = 'badge off';
    setTimeout(connecter, 3000);
  };
  ws.onmessage = (m) => {
    const e = JSON.parse(m.data);
    if (e.type === 'etat') { rendreEtat(e.data); return; }
    if (e.type === 'broker_connecte') {
      const b = document.getElementById('mode');
      b.textContent = e.data.mode;
      b.style.display = 'inline-block';
      if (e.data.mode.includes('REEL')) b.className = 'badge off';
      return;
    }
    rendreFlux(e);
    rendreOrdres(e);
  };
}
connecter();
</script>
</body>
</html>
"""
