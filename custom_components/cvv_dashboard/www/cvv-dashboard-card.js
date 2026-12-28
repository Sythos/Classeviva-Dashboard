/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Sythos <sythos@gmail.com>
 * Author: Sythos <sythos@gmail.com>
 *
 * MIT License
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */

/**
 * CVV Dashboard Card — plancia per l'integrazione CVV Dashboard (registro ClasseViva).
 *
 * Installazione:
 *   la card viaggia dentro l'integrazione CVV Dashboard e viene caricata da sola:
 *   non serve registrare nessuna risorsa. Basta aggiungere alla dashboard
 *        type: custom:cvv-dashboard-card
 *
 * Opzioni comuni:
 *   vista       medie | voti | bacheca | agenda | note | scrutini | compiti | assenze | colloqui | combo
 *   account     parte dell'entity_id, se hai piu' studenti; con nomi uguali, l'ID del dispositivo
 *   anno_scolastico  anno selezionato, per esempio "26/27"; senza valore usa il più recente
 *   titolo      testo dell'intestazione ("" per nasconderla)
 *   animazioni  true | false                                (default: true)
 *   selettore_anno  true | false: menu per cambiare anno scolastico (default: true)
 *               "anno_scolastico" resta l'anno di partenza; la scelta fatta nel menu
 *               viene ricordata dal browser. "Automatico" segue l'anno in corso
 *               (il nuovo anno parte il 1° settembre).
 *
 * Solo per vista: medie
 *   layout      auto | verticale | orizzontale                (default: auto)
 *               auto = cerchio a sinistra e linee a destra se c'e' spazio,
 *               impilati se la card e' stretta
 *   dimensione  diametro del cerchio in px                  (default: 170)
 *   periodi     true | false, le linee dei quadrimestri     (default: true)
 *   massimo     voto massimo della scala                    (default: 10)
 *               (vale anche per il cerchio della vista voti)
 *
 * Pagina per il menu laterale (panel_custom, elemento cvv-dashboard-card-panel):
 *   accetta le opzioni della card sotto `config`, piu':
 *   studenti    elenco di account da mostrare, nell'ordine indicato   (default: tutti)
 *               ogni voce e' un account ("luca") oppure { account, nome }
 */

// Alza questo numero a ogni modifica: compare nella console del browser e
// serve a capire al volo se la pagina sta usando il file nuovo o quello in cache.
const VERSIONE = "0.4.26";

const VISTE = [
  { id: "medie", nome: "Medie", icona: "◎" },
  { id: "voti", nome: "Voti", icona: "▤" },
  { id: "bacheca", nome: "Bacheca", icona: "✉" },
  { id: "agenda", nome: "Agenda", icona: "▦" },
  { id: "note", nome: "Annotazioni", icona: "✎" },
  { id: "scrutini", nome: "Scrutini", icona: "★" },
  { id: "compiti", nome: "Compiti", icona: "📝" },
  { id: "assenze", nome: "Assenze e Ritardi", icona: "⏱" },
  { id: "colloqui", nome: "Colloqui", icona: "☎" },
];

// Sottomenù della vista Annotazioni.
const SOTTO_NOTE = [
  { id: "annotazione", nome: "Annotazioni" },
  { id: "disciplinare", nome: "Note disciplinari" },
];

const AVVISO_NOTA = "Premi «da leggere» per scaricare la nota: ClasseViva registra la presa visione.";
const ESITI_NOTA = {
  errore: "Lettura non riuscita: il portale non l'ha confermata. Puoi riprovare.",
  incerta: "Esito incerto: la richiesta non viene ripetuta da sola. " +
    "Se riprovi, prima viene controllato lo stato della nota.",
  non_trovata: "Nota non trovata. Aggiorna la pagina e riprova.",
};

// Retained data is valid but possibly old: information, not a warning.
const INFO_CONSERVATO = `<div class="info-dati" role="status">Dati provenienti dalla memoria, potrebbero non essere aggiornati per indisponibilità del sito ClasseViva</div>`;

// Chiave [ora, minuti] di un evento: stessa regola di ora_ordine in absences.py.
function oraOrdine(ora) {
  const m = /^([0-9]+)\s*(?::([0-5][0-9](?![0-9]))?.*)?$/.exec(String(ora ?? "").trim());
  return m ? [Number(m[1]), Number(m[2] || 0)] : [0, 0];
}

// The one rule for an average: a finite number or a numeric text. Zero is valid.
// Other values give null: the card shows them as unavailable.
function valoreMedia(valore) {
  const n = typeof valore === "number" ? valore
    : typeof valore === "string" && valore.trim() ? Number(valore) : NaN;
  return Number.isFinite(n) ? n : null;
}

function annoInizio(valore) {
  const numeri = String(valore || "").match(/\d+/g);
  if (!numeri) return null;
  let anno = parseInt(numeri[0], 10);
  if (numeri[0].length <= 2) anno += 2000;
  return anno >= 2000 && anno <= 2099 ? anno : null;
}

// "entry_id" della bacheca: per un anno caricato su richiesta e' la chiave interna
// "<entry_id>:<anno>". Il servizio vuole l'entry configurata e l'anno separati.
function bersaglioAzione(chiave) {
  const testo = String(chiave || "");
  if (!testo) return {};
  const i = testo.lastIndexOf(":");
  if (i < 0) return { entry_id: testo };
  const anno = parseInt(testo.slice(i + 1), 10);
  return Number.isInteger(anno)
    ? { entry_id: testo.slice(0, i), anno }
    : { entry_id: testo };
}

/** Key of an opened notice: the entry (student), the school year and the publication. */
function chiaveAperta(entry, anno, pubId) {
  return JSON.stringify([String(entry || ""), String(anno ?? ""), String(pubId)]);
}

// "YYYY-MM-DD" of a text that starts with a real date, else "". Other types give "".
function giornoValido(valore) {
  const m = typeof valore === "string" && /^(\d{4}-\d{2}-\d{2})(?:$|[T ])/.exec(valore);
  if (!m) return "";
  const data = new Date(`${m[1]}T00:00:00Z`);
  return !isNaN(data) && data.toISOString().startsWith(m[1]) ? m[1] : "";
}

function annoEtichetta(anno) {
  return `${String(anno % 100).padStart(2, "0")}/${String((anno + 1) % 100).padStart(2, "0")}`;
}

// School year of a local date "YYYY-MM-DD": the new year starts on 1 September.
function annoDelGiorno(giorno) {
  const anno = Number(giorno.slice(0, 4));
  return Number(giorno.slice(5, 7)) >= 9 ? anno : anno - 1;
}

// Today as a local date in the Home Assistant time zone, the zone of the event dates.
// Without a valid zone the browser gives the date.
function giornoLocale(fuso, adesso = new Date()) {
  const opzioni = { year: "numeric", month: "2-digit", day: "2-digit" };
  let formato;
  try {
    formato = new Intl.DateTimeFormat("en-US", { ...opzioni, timeZone: fuso || undefined });
  } catch (err) {
    formato = new Intl.DateTimeFormat("en-US", opzioni);
  }
  const parti = {};
  formato.formatToParts(adesso).forEach((p) => { parti[p.type] = p.value; });
  return `${parti.year}-${parti.month}-${parti.day}`;
}

const PREFISSO_ANNO = "cvv-dashboard-card:anno:";

// Scelta esplicita di "Automatico": vale anche quando la configurazione ha un anno fisso.
const ANNO_AUTO = "auto";

function leggiAnnoSalvato(chiave) {
  try {
    const valore = localStorage.getItem(PREFISSO_ANNO + chiave);
    if (valore === ANNO_AUTO) return ANNO_AUTO;
    return valore ? annoInizio(valore) : null;
  } catch (e) {
    return null; // storage non disponibile
  }
}

function salvaAnno(chiave, anno) {
  try {
    if (anno === null) localStorage.removeItem(PREFISSO_ANNO + chiave);
    else localStorage.setItem(PREFISSO_ANNO + chiave, String(anno));
  } catch (e) { /* storage non disponibile */ }
}

// Id dei sensori: sensor.cvv_dashboard_<studente>[_<anno>_<anno>]_<etichetta>[_<n>].
// Home Assistant aggiunge _<n> quando un id esiste gia'.
const ID_SENSORE = new RegExp(
  "^sensor\\.cvv_dashboard_(.+?)(?:_\\d{2,4}_\\d{2,4})?_" +
  "(media|voti|file_docenti|bacheca|note|scrutini|agenda|colloqui|assenze_e_ritardi|lezioni)(_\\d+)?$"
);

/** Studente e tipo di un sensore CVV Dashboard, o null se l'id non ha la forma nota. */
function leggiId(id) {
  const m = ID_SENSORE.exec(String(id || "").toLowerCase());
  // Con il suffisso _<n> lo studente non e' certo: resta null.
  return m ? { studente: m[3] ? null : m[1], tipo: m[2] } : null;
}

/** Vero se l'id e' di un sensore CVV Dashboard del tipo indicato. */
function sensoreDiTipo(id, tipo) {
  const letto = leggiId(id);
  return Boolean(letto) && letto.tipo === tipo;
}

/** Studente di un sensore CVV Dashboard, o null se non e' noto. */
function studenteDaId(id) {
  const letto = leggiId(id);
  return letto ? letto.studente : null;
}

/** Account key of a CVV Dashboard device: its identifier without the school year. */
function chiaveDispositivo(dispositivo) {
  const voce = ((dispositivo && dispositivo.identifiers) || []).find((x) => x && x[0] === "cvv_dashboard");
  // The portal server marker stays: two servers can use the same student number.
  return voce ? String(voce[1]).replace(/^([^_]+)_\d{4}(?=_|$)/, "$1") : null;
}

/** Account key of a sensor, from its device. null when Home Assistant gives no device link. */
function accountDi(hass, id) {
  const voce = ((hass && hass.entities) || {})[id];
  return voce && voce.device_id ? chiaveDispositivo((hass.devices || {})[voce.device_id]) : null;
}

/**
 * Account key for the value of the `account` option: an account key, a device ID or
 * the student part of an entity ID. Two accounts can have the same student part. Then
 * the value selects one: first the account with the Voti sensor without a school year.
 */
function chiaveAccount(hass, account) {
  const filtro = String(account || "").toLowerCase();
  if (!filtro || !hass) return null;
  for (const [id, dispositivo] of Object.entries(hass.devices || {})) {
    const chiave = chiaveDispositivo(dispositivo);
    if (chiave && (chiave.toLowerCase() === filtro || id.toLowerCase() === filtro)) return chiave;
  }
  const base = `sensor.cvv_dashboard_${filtro}_voti`;
  const ordine = (id) => (id === base ? 0 : leggiId(id).tipo === "voti" ? 1 : 2);
  const primo = Object.keys(hass.states || {})
    .filter((id) => studenteDaId(id) === filtro && accountDi(hass, id))
    .sort()
    .sort((a, b) => ordine(a) - ordine(b))[0];
  return primo ? accountDi(hass, primo) : null;
}

/**
 * Test for the sensors of one account (no value: every sensor). The device decides.
 * Without a device link, the student part of the entity ID must match exactly.
 */
function filtroStudente(hass, account) {
  const filtro = String(account || "").toLowerCase();
  if (!filtro) return () => true;
  const chiave = chiaveAccount(hass, filtro);
  return (id) => {
    const altra = chiave && accountDi(hass, id);
    return altra ? altra === chiave : studenteDaId(id) === filtro;
  };
}

/** Vero se i due sensori sono di studenti diversi. Il dispositivo decide per primo. */
function studentiDiversi(hass, idA, idB) {
  const contoA = accountDi(hass, idA);
  const contoB = accountDi(hass, idB);
  if (contoA && contoB) return contoA !== contoB;
  const a = studenteDaId(idA);
  const b = studenteDaId(idB);
  if (a && b) return a !== b;
  const dispositivo = (id) => ((hass.entities || {})[id] || {}).device_id;
  const dispA = dispositivo(idA);
  const dispB = dispositivo(idB);
  return Boolean(dispA && dispB && dispA !== dispB);
}

function anniCard(hass, account, voti) {
  if (!hass || !hass.states) return [];
  const anni = new Map();
  if (voti) {
    const ent = hass.states[voti];
    const anno = annoInizio(ent && ent.attributes && ent.attributes.anno);
    if (anno !== null) anni.set(anno, annoEtichetta(anno));
    // Senza un filtro studente non possiamo attribuire altri anni allo stesso account.
    if (!account) return [...anni.entries()].map(([year, etichetta]) => ({ anno: year, etichetta }));
  }
  const mio = filtroStudente(hass, account);
  Object.entries(hass.states).forEach(([id, ent]) => {
    if (!sensoreDiTipo(id, "voti")) return;
    if (!mio(id)) return;
    const anno = annoInizio(ent.attributes && ent.attributes.anno);
    if (anno !== null) anni.set(anno, annoEtichetta(anno));
  });
  return [...anni.entries()]
    .sort(([a], [b]) => b - a)
    .map(([anno, etichetta]) => ({ anno, etichetta }));
}

// Scala di colore continua: rosso sotto il 5, ambra verso il 6, verde sopra.
const SCALA = [
  { v: 0, c: "#c62828" },
  { v: 4.5, c: "#e53935" },
  { v: 5.5, c: "#fb8c00" },
  { v: 6, c: "#fdd835" },
  { v: 7, c: "#7cb342" },
  { v: 8.5, c: "#43a047" },
  { v: 10, c: "#2e7d32" },
];

const GIALLO = "#D7D765";
const AZZURRO = "#A5D7FD";

const STILE_AVVISO = `
  .avviso-aggiornamento { display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0;
                 width: 1.35em; height: 1.35em; margin: 0 8px 0 0; padding: 0; border: none;
                 border-radius: 50%; background: #ffc107; color: #000; font: inherit;
                 font-size: .8em; font-weight: 700; line-height: 1; cursor: pointer;
                 vertical-align: middle; }
  .avviso-aggiornamento:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
`;

const STILE = `
  :host { display: block; }

  .cvv {
    container-type: inline-size;
    background: var(--ha-card-background, var(--card-background-color, #fff));
    border-radius: var(--ha-card-border-radius, 14px);
    box-shadow: var(--ha-card-box-shadow, none);
    border: var(--ha-card-border-width, 1px) solid var(--divider-color, #e0e0e0);
    color: var(--primary-text-color);
    overflow: hidden;
  }

  /* ---------- intestazione ---------- */
  .testa { display: flex; align-items: baseline; gap: 10px; padding: 18px 20px 0; flex-wrap: wrap; }
  .titolo { font-size: 1.15rem; font-weight: 500; margin: 0; flex: 1; letter-spacing: .2px; }
  .selanno { font: inherit; font-size: .78rem; color: var(--secondary-text-color); background: transparent;
             border: 1px solid var(--divider-color, #e0e0e0); border-radius: 8px; padding: 3px 8px;
             cursor: pointer; max-width: 100%; }
  .selanno:hover { color: var(--primary-text-color); border-color: var(--secondary-text-color); }
  .selanno:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
  .anno { font-size: .75rem; color: var(--secondary-text-color); letter-spacing: .4px;
          text-transform: uppercase; }

  /* ---------- schede ---------- */
  /* Gap e padding si stringono con la larghezza: prima si riduce lo spazio,
     poi restano le sole icone, e solo alla fine compare lo scorrimento. */
  .tabs { position: relative; display: flex; gap: clamp(0px, calc((100cqw - 400px) / 40), 2px);
          padding: 14px 12px 0;
          border-bottom: 1px solid var(--divider-color); overflow-x: auto;
          scrollbar-width: none; }
  .tabs::-webkit-scrollbar { display: none; }
  .tab { --pad: clamp(6px, calc((100cqw - 500px) / 8), 14px);
         position: relative; background: none; border: none; color: var(--secondary-text-color);
         cursor: pointer; padding: 9px var(--pad) 11px; font-size: .88rem; font-family: inherit;
         white-space: nowrap; border-radius: 8px 8px 0 0; display: flex; align-items: center; gap: 6px;
         transition: color .22s ease, background .22s ease; }
  .tab:hover { color: var(--primary-text-color); background: var(--secondary-background-color); }
  .tab.attivo { color: var(--primary-color); font-weight: 500; }
  .tab:focus-visible, .corpo:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
  .tab .glifo { font-size: 1rem; line-height: 1; }
  /* La linea di selezione è ancorata al pulsante stesso (::after) invece di
     essere un elemento posizionato a mano: così non può disallinearsi, qualunque
     siano padding, badge, font o larghezza della card. */
  .tab.attivo::after { content: ""; position: absolute; left: var(--pad); right: var(--pad);
                       bottom: 0; height: 2px; background: var(--primary-color);
                       border-radius: 2px 2px 0 0; animation: comparsa .3s ease both; }
  @keyframes comparsa { from { opacity: 0; transform: scaleX(.35); } }

  /* Card stretta (colonna del layout Masonry): restano le sole icone, così le
     schede ci stanno tutte invece di finire fuori dal bordo. */
  @container (max-width: 460px) {
    .tab { --pad: clamp(4px, calc((100cqw - 300px) / 16), 9px); }
    .tab .etichetta { display: none; }
    .tab.attivo .etichetta { display: inline; }
    .tab .glifo { font-size: 1.15rem; }
  }
  @container (max-width: 300px) {
    .tab.attivo .etichetta { display: none; }
  }

  /* ---------- corpo ---------- */
  .corpo { padding: 20px; }
  .anima .corpo { animation: entra .34s cubic-bezier(.22,1,.36,1) both; }
  .anima .corpo.da-destra { animation-name: entraDestra; }
  .anima .corpo.da-sinistra { animation-name: entraSinistra; }
  @keyframes entra { from { opacity: 0; transform: translateY(6px); } }
  @keyframes entraDestra { from { opacity: 0; transform: translateX(22px); } }
  @keyframes entraSinistra { from { opacity: 0; transform: translateX(-22px); } }

  .vuoto { color: var(--secondary-text-color); font-style: italic; padding: 6px 0; }

  /* ---------- medie: cerchio + linee ---------- */
  .medie { display: flex; flex-direction: column; align-items: center; gap: 22px;
           padding-bottom: 10px; }
  .blocco-cerchio { display: flex; flex-direction: column; align-items: center; flex-shrink: 0; }
  /* disposizione in riga: cerchio a sinistra, linee dei periodi a destra */
  .medie.riga { flex-direction: row; align-items: center; justify-content: flex-start;
                gap: 30px; }
  .medie.riga .linee { flex: 1; max-width: none; }
  /* "auto": va in riga da sola non appena la CARD (non la finestra) è larga abbastanza */
  @container (min-width: 500px) {
    .medie.auto { flex-direction: row; align-items: center; justify-content: flex-start;
                  gap: 30px; }
    .medie.auto .linee { flex: 1; max-width: none; }
  }
  .cerchio { position: relative; flex-shrink: 0; }
  .cerchio svg { display: block; transform: rotate(-90deg); }
  .cerchio .traccia { stroke: var(--divider-color); opacity: .5; }
  .anima .cerchio .arco { animation: riempi 1.1s cubic-bezier(.22,1,.36,1) both; }
  @keyframes riempi { from { stroke-dashoffset: var(--vuoto); } }
  .cerchio .dentro { position: absolute; inset: 0; display: flex; flex-direction: column;
                     align-items: center; justify-content: center; }
  .cerchio .num { font-weight: 200; line-height: .95; letter-spacing: -1px;
                  font-variant-numeric: tabular-nums; }
  .anima .cerchio .num { animation: sfuma .5s .25s ease both; }
  @keyframes sfuma { from { opacity: 0; transform: scale(.9); } }
  .cerchio .eti { color: var(--secondary-text-color); letter-spacing: 1.6px;
                  text-transform: uppercase; margin-top: 5px; }
  .cerchio .sotto { text-align: center; color: var(--secondary-text-color); margin-top: 14px; }

  .linee { display: flex; flex-direction: column; gap: 14px; width: 100%; max-width: 340px; }
  .linea .cap { display: flex; justify-content: space-between; align-items: baseline;
                margin-bottom: 6px; gap: 10px; }
  .linea .nome { font-size: .78rem; color: var(--secondary-text-color); letter-spacing: .5px;
                 text-transform: uppercase; white-space: nowrap; }
  .linea .val { font-size: 1rem; font-weight: 500; font-variant-numeric: tabular-nums; }
  .pista { height: 6px; border-radius: 99px; background: var(--divider-color); overflow: hidden; }
  .pista > span { display: block; height: 100%; border-radius: 99px; width: var(--w); }
  .anima .pista > span { animation: cresci .9s cubic-bezier(.22,1,.36,1) both;
                         animation-delay: var(--ritardo); }
  @keyframes cresci { from { width: 0; } }

  /* ---------- voti ---------- */
  .sommario { display: flex; align-items: center; gap: 18px; margin-bottom: 18px; }
  .sommario .d { display: flex; flex-direction: column; gap: 3px; font-size: .8rem;
                 color: var(--secondary-text-color); }
  .sommario .d strong { font-size: 1rem; font-weight: 500; color: var(--primary-text-color); }
  .materia { margin-bottom: 13px; }
  .materia .riga { display: flex; justify-content: space-between; font-size: .88rem;
                   margin-bottom: 5px; gap: 8px; }
  .materia .nome { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .materia .val { font-weight: 500; flex-shrink: 0; font-variant-numeric: tabular-nums; }

  .voti { display: flex; flex-direction: column; gap: 7px; margin-top: 8px; }
  .voto-riga { display: flex; align-items: center; gap: 10px; min-width: 0; }
  .voto-materia { flex: 1 1 0; min-width: 0; overflow: hidden; text-overflow: ellipsis;
                  white-space: nowrap; }
  .voto { display: inline-flex; flex-direction: column; align-items: flex-end; flex-shrink: 0;
          min-width: 44px;
          padding: 6px 8px; border-radius: 10px; color: #fff; font-weight: 600; font-size: .95rem;
          transition: transform .18s ease; }
  .voto:hover { transform: translateY(-2px) scale(1.04); }
  .voto small { font-weight: 400; font-size: .62rem; opacity: .85; margin-top: 1px; }
  .anima .voto { animation: salta .4s cubic-bezier(.22,1,.36,1) both;
                 animation-delay: var(--ritardo); }
  @keyframes salta { from { opacity: 0; transform: translateY(8px) scale(.9); } }

  h4.sez { margin: 22px 0 2px; font-size: .72rem; letter-spacing: 1.4px; font-weight: 500;
           text-transform: uppercase; color: var(--secondary-text-color); }

  /* ---------- bacheca ---------- */
  .assenza { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 8px 0;
             border-bottom: 1px solid var(--divider-color); }
  .anima .assenza { animation: entra .4s ease both; animation-delay: var(--ritardo); }
  .assenza .data, .assenza .ora { font-size: .82rem; font-variant-numeric: tabular-nums; }
  .assenza .tit { flex: 1; min-width: 120px; }
  .assenza .motivo { width: 100%; font-size: .85rem; color: var(--secondary-text-color); }
  .assenza .stato-assenza { font-weight: 600; }
  .assenza.giustificata .stato-assenza { color: var(--success-color, #2e7d32); }
  .assenza.da-giustificare .stato-assenza { color: var(--error-color, #c62828); }
  .assenza.non-confermata .stato-assenza { color: var(--warning-color, #b26a00); }
  .colloquio { padding: 8px 0; border-bottom: 1px solid var(--divider-color); }
  .anima .colloquio { animation: entra .4s ease both; animation-delay: var(--ritardo); }
  .riga-colloquio { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; width: 100%;
                    background: none; border: none; padding: 0; font: inherit; text-align: left;
                    color: var(--primary-text-color); }
  button.riga-colloquio { cursor: pointer; }  .riga-colloquio .data, .riga-colloquio .ora { font-size: .82rem; font-variant-numeric: tabular-nums; }
  .riga-colloquio .tit { flex: 1; min-width: 120px; }
  .riga-colloquio .stato-colloquio { margin-left: auto; text-align: right; white-space: nowrap; }
  .avviso-colloqui, .avviso-dati { color: var(--warning-color, #b26a00); font-weight: 600; padding: 6px 0; }
  .info-dati { color: var(--primary-text-color); padding: 6px 0; }
  .colloquio.prenotato .stato-colloquio { color: var(--success-color, #2e7d32); font-weight: 700; }
  .colloquio .dettagli { font-size: .85rem; margin-top: 6px; padding-left: 8px;
                         color: var(--secondary-text-color); }
  .colloquio .dettagli[hidden] { display: none; }
  .colloquio .dettagli a { color: var(--primary-color); }
  .colloquio .messaggio-colloquio { margin-top: 4px; white-space: pre-wrap; overflow-wrap: anywhere; }
  .com { padding: 14px 0; border-bottom: 1px solid var(--divider-color); }
  .com:last-child { border-bottom: none; }
  .anima .com { animation: entra .4s ease both; animation-delay: var(--ritardo); }
  .com .cap { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .com .tit { font-weight: 500; flex: 1; min-width: 190px; line-height: 1.35; }
  .com.nuova { position: relative; padding-left: 14px; }
  .com.nuova::before { content: ""; position: absolute; left: 0; top: 18px; width: 6px; height: 6px;
                       border-radius: 50%; background: var(--error-color, #e53935); }
  .com.nuova .tit { font-weight: 700; }
  .com .data { font-size: .74rem; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .com .testo { font-size: .87rem; color: var(--secondary-text-color); margin-top: 7px;
                white-space: pre-wrap; line-height: 1.45; }
  .com .testo strong { color: var(--primary-text-color); font-weight: 600; }
  .com .testo a { color: var(--primary-color); }
  /* niente pre-wrap: è testo scritto dalla card, non contenuto del registro */
  .com .avviso { font-size: .8rem; color: var(--secondary-text-color); margin-top: 7px;
                 line-height: 1.4; opacity: .85; }
  .tag { font-size: .66rem; padding: 2px 8px; border-radius: 99px; background: var(--divider-color);
         color: var(--secondary-text-color); letter-spacing: .4px; text-transform: uppercase; }
  .tag.viva { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .tag.nuovo { background: var(--error-color, #e53935); color: #fff; }
  button.leggi-nota { border: none; font-family: inherit; cursor: pointer; text-decoration: underline; }
  button.leggi-nota:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  button.leggi-nota:disabled { opacity: .6; cursor: default; }
  /* insufficienze: leggibile a parole, non una crocetta scambiata per una "x" */
  .tag.insuff { background: color-mix(in srgb, var(--error-color, #e53935) 22%, transparent);
                color: var(--error-color, #e53935); text-transform: none; letter-spacing: 0; }
  .materia .tag { text-transform: none; letter-spacing: 0; font-weight: 400; }
  .tag.pulita { background: color-mix(in srgb, #43a047 22%, transparent); color: #6abf6e; }
  /* il nome è un pulsante: apre il dettaglio della materia */
  .materia .nome { background: none; border: none; padding: 0; font: inherit; text-align: left;
                   color: var(--primary-text-color); cursor: pointer; overflow: hidden;
                   text-overflow: ellipsis; white-space: nowrap;
                   border-bottom: 1px dashed transparent; transition: border-color .18s ease; }
  .materia .nome:hover { border-bottom-color: var(--secondary-text-color); }

  /* ---------- dettaglio materia ---------- */
  dialog.dettaglio { border: none; padding: 0; max-width: min(560px, 92vw); width: 100%;
                     border-radius: 14px; background: var(--card-background-color, #fff);
                     color: var(--primary-text-color);
                     box-shadow: 0 12px 40px rgba(0,0,0,.5); }
  dialog.dettaglio::backdrop { background: rgba(0,0,0,.55); backdrop-filter: blur(2px); }
  dialog.dettaglio[open] { animation: apri .26s cubic-bezier(.22,1,.36,1) both; }
  @keyframes apri { from { opacity: 0; transform: translateY(12px) scale(.97); } }
  .dett-testa { display: flex; align-items: baseline; gap: 10px; padding: 18px 56px 12px 20px;
                border-bottom: 1px solid var(--divider-color); }
  .dett-testa h3 { margin: 0; font-size: 1.05rem; font-weight: 500; flex: 1; }
  .dett-media { font-size: 1.5rem; font-weight: 300; font-variant-numeric: tabular-nums; }
  .dett-corpo { padding: 8px 20px 18px; max-height: 60vh; overflow-y: auto; }
  .dett-riga { display: flex; align-items: center; gap: 12px; padding: 9px 0;
               border-bottom: 1px solid var(--divider-color); }
  .dett-riga:last-child { border-bottom: none; }
  .dett-riga .d { font-size: .78rem; color: var(--secondary-text-color); min-width: 78px;
                  font-variant-numeric: tabular-nums; }
  .dett-riga .t { flex: 1; font-size: .85rem; color: var(--secondary-text-color); }
  .dett-riga .v { font-weight: 600; color: #fff; border-radius: 8px; padding: 4px 10px;
                  min-width: 42px; text-align: center; }
  .dett-chiudi { position: absolute; top: 12px; right: 14px; background: none; border: none;
                 color: var(--secondary-text-color); font-size: 1.3rem; cursor: pointer;
                 line-height: 1; padding: 4px 8px; border-radius: 8px; }
  .dett-chiudi:hover { background: var(--secondary-background-color); color: var(--primary-text-color); }
  .file { display: inline-flex; align-items: center; gap: 6px; margin: 8px 8px 0 0; padding: 6px 12px;
          background: var(--secondary-background-color); border-radius: 99px; font-size: .8rem;
          color: var(--primary-color); text-decoration: none; transition: transform .18s ease,
          filter .18s ease; }
  .file:hover { transform: translateY(-1px); filter: brightness(1.12); }
  .apri { background: none; border: 1px solid var(--primary-color); color: var(--primary-color);
          border-radius: 99px; padding: 5px 13px; font-size: .76rem; cursor: pointer;
          font-family: inherit; margin-top: 9px; transition: background .18s ease, color .18s ease; }
  .apri:hover { background: var(--primary-color); color: var(--text-primary-color, #fff); }

  /* ---------- controlli ---------- */
  .barra-azioni, .sottomenu { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
  .chip { background: none; border: 1px solid var(--divider-color); color: var(--secondary-text-color);
          border-radius: 99px; padding: 5px 13px; font-size: .78rem; cursor: pointer;
          font-family: inherit; display: inline-flex; align-items: center; gap: 6px;
          transition: background .18s ease, color .18s ease, border-color .18s ease; }
  .chip:hover { color: var(--primary-text-color); border-color: var(--primary-color); }
  .chip.acceso { background: var(--primary-color); border-color: var(--primary-color);
                 color: var(--text-primary-color, #fff); }
  .chip:disabled { opacity: .6; cursor: default; }
  .pill { background: var(--divider-color); border-radius: 99px; padding: 0 6px; font-size: .7rem; }
  .chip.acceso .pill { background: rgba(255,255,255,.25); }

  /* ---------- agenda ---------- */
  .giorno { margin-bottom: 18px; }
  .anima .giorno { animation: entra .4s ease both; animation-delay: var(--ritardo); }
  .giorno h4 { margin: 0 0 8px; font-size: .74rem; color: var(--primary-color); letter-spacing: 1.2px;
               text-transform: uppercase; font-weight: 500; }
  .ev { display: flex; gap: 12px; padding: 7px 0; font-size: .88rem; }
  .ev .ora { color: var(--secondary-text-color); font-size: .76rem; min-width: 42px; flex-shrink: 0;
             padding-top: 2px; font-variant-numeric: tabular-nums; }
  .ev .cosa { flex: 1; line-height: 1.4; }
  .ev .cosa small { display: block; color: var(--secondary-text-color); margin-top: 2px; }
  .pallino { width: 3px; border-radius: 99px; flex-shrink: 0; }

  .versione { text-align: right; padding: 0 14px 8px; font-size: .65rem;
              color: var(--secondary-text-color); opacity: .6; }

  @media (prefers-reduced-motion: reduce) {
    .anima *, .anima .corpo { animation: none !important; transition: none !important; }
  }
  ${STILE_AVVISO}
`;

// Avviso di aggiornamento dal Marketplace: un "!" giallo prima del nome dello studente.
const REPOSITORY_AVVISO = "sythos/classeviva-dashboard";
const ETICHETTA_AVVISO = "Open Home Assistant updates";

// Stato condiviso da tutte le card e dal pannello. Solo un amministratore vede l'avviso:
// il comando del Marketplace richiede i diritti di amministratore e solo lui può aggiornare.
// Nessun polling: la lista si rilegge quando cambia lo stato di un'entità update del Marketplace.
const avvisoAggiornamento = {
  idRepository: null,   // id di questo repository se il Marketplace segnala un aggiornamento
  impronta: null,
  ascoltatori: new Set(),

  _improntaDi(hass) {
    if (!hass || !hass.user || !hass.user.is_admin) return "";
    const stati = hass.states || {};
    const entita = hass.entities || {};
    const update = Object.keys(stati)
      .filter((id) => id.startsWith("update.") && entita[id] && entita[id].platform === "marketplace")
      .map((id) => `${id}:${stati[id].state}:${(stati[id].attributes || {}).latest_version}`);
    return `admin|${update.join("|")}`;
  },

  aggiorna(hass) {
    const impronta = this._improntaDi(hass);
    if (impronta === this.impronta) return;
    this.impronta = impronta;
    if (!impronta) {
      this._imposta(null);
      return;
    }
    let chiamata;
    try {
      chiamata = Promise.resolve(hass.callWS({ type: "marketplace/repositories/list" }));
    } catch (err) {
      chiamata = Promise.reject(err);
    }
    chiamata.then((lista) => {
      if (this.impronta !== impronta) return;
      const repo = Array.isArray(lista)
        ? lista.find((r) => r && String(r.full_name || "").toLowerCase() === REPOSITORY_AVVISO)
        : null;
      this._imposta(repo && repo.pending_upgrade && repo.id !== undefined ? String(repo.id) : null);
    }).catch(() => {
      // Marketplace assente o non raggiungibile: niente avviso, nuovo tentativo al cambio di stato.
      if (this.impronta === impronta) this._imposta(null);
    });
  },

  _imposta(id) {
    if (id === this.idRepository) return;
    this.idRepository = id;
    this.ascoltatori.forEach((funzione) => funzione());
  },

  apri() {
    if (!this.idRepository) return;
    // Solo la navigazione: l'utente rivede e completa l'aggiornamento in Home Assistant.
    history.pushState(null, "", "/config/updates");
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  },

  crea() {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "avviso-aggiornamento";
    b.textContent = "!";
    b.title = ETICHETTA_AVVISO;
    b.setAttribute("aria-label", ETICHETTA_AVVISO);
    b.addEventListener("click", (e) => {
      e.stopPropagation();
      e.preventDefault();
      this.apri();
    });
    return b;
  },

  /** Mette o toglie l'avviso come primo figlio di `contenitore`. */
  sincronizza(contenitore) {
    if (!contenitore) return;
    const presente = contenitore.querySelector(".avviso-aggiornamento");
    if (Boolean(presente) === Boolean(this.idRepository)) return;
    if (presente) presente.remove();
    else contenitore.prepend(this.crea());
  },
};

class CvvDashboardCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    // Una pagina che arriva prima di setConfig non deve fermare la card.
    this._config = {};
    this._vista = null;
    this._impronta = null;
    this._espansi = new Set();
    this._aperteOra = new Set();
    // changes with the view, the student or the year: a late answer belongs to the old one
    this._contesto = 0;
    // partial or failed load of notice texts: {entry, messaggio}
    this._esitoTesti = null;
    this._annoContesto = null;
    // per chiave opaca della nota: richiesta in corso o ultimo errore, e testi letti
    this._noteStato = new Map();
    this._noteLette = new Map();
    this._direzione = 0;
    this._soloNonLette = false;
    this._sottoNota = null;
    this._datiEntita = null;
    this._nome = "";
    this._richiesta = null;
    // changes with each card data request: only the latest answer changes the card
    this._idRichiesta = 0;
    // esito dell'ultimo aggiornamento sul server e momento della nuova richiesta
    this._aggiornamento = null;
    this._riprovaAlle = null;
    this._timerRiprova = null;
    this._ripresa = false;
    this._annoUtente = null;
    this._anniServer = [];
    this._anniConfermati = false;
    this._anniMenu = [];
    // tab that had the keyboard focus when a message replaced the tabs
    this._schedaSospesa = null;
    // selected view of the last draw
    this._vistaDisegnata = null;
    // day of the last draw: an open card draws again when the date changes
    this._giorno = null;
    this._timerGiorno = null;
  }

  setConfig(config) {
    this._config = config || {};
    const v = this._config.vista;
    if (v && v !== "combo" && !VISTE.some((x) => x.id === v)) {
      throw new Error(
        `vista "${v}" non valida: usa medie, voti, bacheca, agenda, note, scrutini, compiti, assenze, colloqui o combo`
      );
    }
    this._vista = v && v !== "combo" ? v : null;
    this._impronta = null;
    this._datiEntita = null;
    this._annullaRichiesta();
    this._nome = "";
    this._azzeraAperte();
    this._azzeraAggiornamento();
    this._anniServer = [];
    this._anniConfermati = false;
    this._sensoreElenco = null;
    this._annoUtente = this._config.selettore_anno === false ? null : leggiAnnoSalvato(this._chiaveAnno());
    // Un hass arrivato prima della configurazione si rielabora con la configurazione nuova.
    if (this._hass) this.hass = this._hass;
  }

  _chiaveAnno() {
    const c = this._config || {};
    // One saved year for each student: "chiave_anno" alone never joins two students.
    const studente = c.account || c.studente || c.voti;
    const chiave = c.chiave_anno && studente ? `${c.chiave_anno}:${studente}` : c.chiave_anno || studente || "tutti";
    return String(chiave).toLowerCase();
  }

  getCardSize() {
    return this._config && this._config.vista === "medie" ? 4 : 8;
  }

  connectedCallback() {
    if (!this._aggiornaAvviso) this._aggiornaAvviso = () => this._sincronizzaAvviso();
    avvisoAggiornamento.ascoltatori.add(this._aggiornaAvviso);
    this._sincronizzaAvviso();
    this._programmaRiprova();
    this._avviaOrologio();
    this._controllaGiorno();
  }

  disconnectedCallback() {
    if (this._aggiornaAvviso) avvisoAggiornamento.ascoltatori.delete(this._aggiornaAvviso);
    this._fermaRiprova();
    this._fermaOrologio();
    this._aperteOra.clear();
  }

  /**
   * One timer for each connected card finds a new day. A check each minute needs no
   * calculation of the next midnight, also across a daylight-saving change. A hidden
   * page can delay the timer, so the card also checks when the page is visible again.
   */
  _avviaOrologio() {
    this._fermaOrologio();
    if (!this._alControllo) this._alControllo = () => this._controllaGiorno();
    document.addEventListener("visibilitychange", this._alControllo);
    this._timerGiorno = setInterval(this._alControllo, 60000);
  }

  _fermaOrologio() {
    if (this._timerGiorno !== null) clearInterval(this._timerGiorno);
    this._timerGiorno = null;
    if (this._alControllo) document.removeEventListener("visibilitychange", this._alControllo);
  }

  _controllaGiorno() {
    if (this._hass && this._giorno !== null && this._giorno !== this._oggi()) this.hass = this._hass;
  }

  /** Draws the data of the card again on a new day, also when no sensor changed. */
  _ridisegnaNuovoGiorno() {
    const prima = this._giorno;
    const oggi = this._oggi();
    if (prima === null || prima === oggi) return;
    this._giorno = oggi;
    if (!this._datiEntita) return;
    // Only these views and the school year marks depend on the date. Another view stays
    // as it is, so an open window does not close.
    if (this._vista !== "agenda" && this._vista !== "compiti" && annoDelGiorno(prima) === annoDelGiorno(oggi)) return;
    this._direzione = 0;
    this._disegna(this._datiEntita);
  }

  /** Forgets the opened notices and the expanded rows when the card leaves their context. */
  _azzeraAperte() {
    this._aperteOra.clear();
    this._esitoTesti = null;
    this._espansi.clear();
    this._contesto += 1;
  }

  /** Drops the pending card data request when the card leaves its data context. */
  _annullaRichiesta() {
    this._idRichiesta += 1;
    this._richiesta = null;
  }

  _fermaRiprova() {
    if (this._timerRiprova !== null) clearTimeout(this._timerRiprova);
    this._timerRiprova = null;
  }

  _azzeraAggiornamento() {
    this._fermaRiprova();
    this._aggiornamento = null;
    this._riprovaAlle = null;
  }

  /** New request after the retry pause or the cache expiry that the server gives, in seconds. */
  _richiediTra(secondi) {
    // one second more: the server time must be over
    this._riprovaAlle = Date.now() + (secondi + 1) * 1000;
    this._programmaRiprova();
  }

  /** Starts the timer of the next request: an on-demand year has no sensors. */
  _programmaRiprova() {
    this._fermaRiprova();
    if (this._riprovaAlle === null || this.isConnected === false) return;
    this._timerRiprova = setTimeout(() => {
      this._timerRiprova = null;
      this._riprovaAlle = null;
      this._impronta = null;
      this._richiesta = null;
      // i dati gia' a video restano, con il loro avviso, fino alla risposta
      this._ripresa = true;
      if (this._hass) this.hass = this._hass;
      this._ripresa = false;
    }, Math.max(0, this._riprovaAlle - Date.now()));
  }

  _htmlAggiornamento() {
    if (!this._aggiornamento || this._aggiornamento.stato !== "errore") return "";
    const quando = String(this._aggiornamento.ultimo || "");
    const ultimo = quando
      ? ` Ultimo aggiornamento riuscito: ${quando.slice(8, 10)}/${quando.slice(5, 7)}/${quando.slice(0, 4)} alle ${quando.slice(11, 16)}.`
      : "";
    return `<div class="avviso-dati" role="status">Aggiornamento dell'anno non riuscito: i dati mostrati non sono aggiornati.${this._esc(ultimo)}</div>`;
  }

  _sincronizzaAvviso() {
    avvisoAggiornamento.sincronizza(this.shadowRoot.querySelector(".titolo"));
  }

  set hass(hass) {
    this._hass = hass;
    avvisoAggiornamento.aggiorna(hass);
    this._leggiStati(hass);
    this._ridisegnaNuovoGiorno();
  }

  /** Selects the school year, then draws or requests the data when something changed. */
  _leggiStati(hass) {
    const scelto = this._selezionaAnno();
    const annoContesto = scelto ? scelto.anno : null;
    if (annoContesto !== this._annoContesto) {
      this._annoContesto = annoContesto;
      this._azzeraAperte();
      // the data on screen belongs to the other year
      this._ripresa = false;
    }
    if (!scelto) {
      this._annullaRichiesta();
      this._azzeraAggiornamento();
      this._annoLink = null;
      if (!this._config.anno_scolastico) {
        const ent = this._entita();
        const impronta = JSON.stringify(
          Object.values(ent).map((e) => (e ? `${e.entity_id}:${e.last_updated}` : "-"))
        );
        if (impronta !== this._impronta) {
          this._impronta = impronta;
          this._datiEntita = ent;
          this._disegna(ent);
        }
        return;
      }
      this._impronta = "nessun-anno";
      this._datiEntita = null;
      this._mostraMessaggio("La selezione dell'anno scolastico richiede l'integrazione CVV Dashboard e un sensore Voti con l'anno scolastico.");
      return;
    }
    if (scelto.nonDisponibile) {
      this._annullaRichiesta();
      this._azzeraAggiornamento();
      this._impronta = `anno-mancante-${scelto.anno}`;
      this._datiEntita = null;
      this._mostraMessaggio(this._config.voti
        ? `Il sensore Voti configurato non appartiene all'anno ${annoEtichetta(scelto.anno)}. Configura il sensore Voti di quell'anno nella card.`
        : `Anno scolastico ${annoEtichetta(scelto.anno)} non configurato in CVV Dashboard. Aggiungi l'anno nelle opzioni dell'integrazione.`, true);
      return;
    }

    this._entitaCard = scelto.entity.entity_id;
    // year of the displayed data, sent with the link request when it is not the configured one
    this._annoLink = scelto.remoto ? scelto.anno : null;
    // The states are also part of a confirmation: the fallback draws them.
    const modo = scelto.daConfermare ? "c" : scelto.remoto ? "r" : "i";
    const impronta = `${scelto.entity.entity_id}:${scelto.anno}:${modo}:${this._improntaStati(scelto.entity)}`;
    if (impronta === this._impronta || impronta === this._richiesta) return;
    this._impronta = impronta;
    this._richiesta = impronta;
    const idRichiesta = ++this._idRichiesta;
    this._fermaRiprova();
    this._riprovaAlle = null;
    // a refresh of the data on screen: they stay also when the request fails
    const rinnovo = this._ripresa && this._datiEntita !== null;
    if (!this._ripresa) {
      this._aggiornamento = null;
      this._datiEntita = null;
      this._mostraMessaggio(`Caricamento anno scolastico ${annoEtichetta(scelto.anno)}…`, true);
    }

    // Con la connessione non ancora pronta callWS puo' fallire subito, senza promessa:
    // l'errore segue lo stesso percorso di un errore di rete e la pagina si riprova.
    let chiamata;
    try {
      chiamata = Promise.resolve(hass.callWS({
        type: "cvv_dashboard/card_data",
        entity_id: scelto.entity.entity_id,
        // sempre: il server non deve rispondere con un altro anno scolastico.
        // The check of a saved year sends no year: it only reads the list of years.
        ...(scelto.daConfermare ? {} : { anno: scelto.anno }),
      }));
    } catch (err) {
      chiamata = Promise.reject(err);
    }
    chiamata.then((risposta) => {
      if (idRichiesta !== this._idRichiesta) return;
      this._richiesta = null;
      this._nome = risposta.nome || "";
      this._anno = risposta.anno;
      this._anniServer = Array.isArray(risposta.anni) ? risposta.anni.filter(Number.isInteger) : [];
      this._anniConfermati = true;
      // The next request about a year without a sensor uses the account of this list.
      this._sensoreElenco = scelto.entity.entity_id;
      // The new list can change the Automatic year: select again before the card draws.
      // A manual or fixed year stays the same, so no second request starts for it.
      const nuovo = scelto.daConfermare ? null : this._selezionaAnno();
      if (scelto.daConfermare || (nuovo && nuovo.anno !== scelto.anno)) {
        this._impronta = null;
        this.hass = this._hass;
        return;
      }
      this._aggiornamento = risposta.aggiornamento || null;
      const attesa = this._aggiornamento && this._aggiornamento.riprova_tra;
      // after a failure the retry pause, after a success the cache expiry of an on-demand year
      const prossima = attesa > 0 ? attesa : this._aggiornamento && this._aggiornamento.scade_tra;
      if (Number.isFinite(prossima)) this._richiediTra(prossima);
      this._datiEntita = { ...(risposta.entita || {}) };
      const esplicite = this._entita();
      for (const chiave of Object.keys(esplicite)) {
        if (this._config[chiave] && esplicite[chiave] &&
            annoInizio(esplicite[chiave].attributes && esplicite[chiave].attributes.anno) === scelto.anno) {
          const entita = esplicite[chiave];
          const completa = this._datiEntita[chiave];
          // I dati completi del server restano; il sensore esplicito da' solo l'entity_id per le azioni.
          // Un sensore di un altro studente porta invece i propri dati, insieme al proprio id.
          this._datiEntita[chiave] = completa && !studentiDiversi(hass, entita.entity_id, scelto.entity.entity_id)
            ? { ...completa, entity_id: entita.entity_id, attributes: { ...completa.attributes } }
            : { ...entita, attributes: { ...entita.attributes } };
        }
      }
      const etichetta = risposta.anno ? annoEtichetta(risposta.anno) : "";
      if (etichetta && this._datiEntita.media) {
        this._datiEntita.media.attributes.anno = etichetta;
      }
      this._disegna(this._datiEntita);
    }).catch((err) => {
      if (idRichiesta !== this._idRichiesta) return;
      this._richiesta = null;
      const precedente = this._aggiornamento;
      this._aggiornamento = null;
      if (err && err.code === "unknown_command") {
        if (!this._config.anno_scolastico) {
          this._datiEntita = this._entitaAnno(scelto.anno, scelto.entity);
          this._disegna(this._datiEntita);
        } else {
          this._mostraMessaggio("La selezione dell'anno scolastico richiede l'integrazione CVV Dashboard.");
        }
        return;
      }
      if (err && err.code === "anno_non_disponibile") {
        // l'impronta resta: non si riprova finche' non cambia qualcosa
        this._datiEntita = null;
        this._mostraMessaggio(err.message || "Anno scolastico non disponibile.", true);
        return;
      }
      const pausa = Number(err && err.translation_placeholders && err.translation_placeholders.riprova_tra);
      if (rinnovo) {
        // l'impronta resta: a richiedere e' il timer
        console.error("cvv-dashboard-card: impossibile aggiornare i dati dell'anno", err);
        this._aggiornamento = { stato: "errore", ultimo: precedente && precedente.ultimo };
        this._richiediTra(pausa >= 0 ? pausa : 300);
        this._disegna(this._datiEntita);
        return;
      }
      if (err && err.code === "anno_errore_temporaneo") {
        // l'impronta resta: a richiedere e' il timer, alla fine della pausa del server
        this._datiEntita = null;
        this._richiediTra(pausa >= 0 ? pausa : 300);
        this._mostraMessaggio(err.message || "Dati dell'anno non disponibili.", true);
        return;
      }
      this._impronta = null;
      console.error("cvv-dashboard-card: impossibile caricare i dati dell'anno", err);
      this._mostraMessaggio("Dati dell'anno non disponibili. Verifica l'integrazione CVV Dashboard e riprova.", true);
    });
  }

  _improntaStati(selezionata) {
    const config = this._config || {};
    const mio = filtroStudente(this._hass, config.account || config.studente);
    const stati = this._hass.states;
    const rilevanti = new Map(Object.entries(stati)
      .filter(([id]) => id.startsWith("sensor.") && id.includes("cvv_dashboard") && mio(id))
    );
    if (selezionata) rilevanti.set(selezionata.entity_id, selezionata);
    for (const chiave of Object.keys(this._entita())) {
      if (config[chiave] && stati[config[chiave]]) rilevanti.set(config[chiave], stati[config[chiave]]);
    }
    return [...rilevanti.entries()]
      .map(([id, ent]) => `${id}:${ent.last_updated}`)
      .sort()
      .join("|");
  }

  /** Anni offerti nel menu: quelli delle istanze configurate piu' quelli del registro. */
  _elencoAnni() {
    const config = this._config || {};
    const anni = new Set(
      anniCard(this._hass, config.account || config.studente, config.voti).map((x) => x.anno)
    );
    for (const anno of this._anniServer) anni.add(anno);
    return [...anni].sort((x, y) => y - x).map((anno) => ({ anno, etichetta: annoEtichetta(anno) }));
  }

  /** Today in the Home Assistant time zone: one date for the school year and the Agenda. */
  _oggi() {
    const config = this._hass && this._hass.config;
    return giornoLocale(config && config.time_zone);
  }

  /** Anno che "Automatico" sceglie: quello in corso se c'e', altrimenti il piu' recente. */
  _annoAutomatico(elenco) {
    const oggi = annoDelGiorno(this._oggi());
    if (elenco.some((x) => x.anno === oggi)) return oggi;
    return elenco.length ? elenco[0].anno : null;
  }

  /** Scelta dell'utente nel menu, poi anno fisso della configurazione, poi automatico. */
  _annoRichiesto(elenco) {
    const fisso = annoInizio(this._config.anno_scolastico);
    if (this._config.selettore_anno === false) return fisso;
    if (this._annoUtente === ANNO_AUTO) return this._annoAutomatico(elenco);
    if (this._annoUtente !== null) return this._annoUtente;
    if (fisso !== null) return fisso;
    return this._annoAutomatico(elenco);
  }

  _selezionaAnno() {
    const config = this._config || {};
    const istanze = anniCard(this._hass, config.account || config.studente, config.voti);
    if (!istanze.length) return null;
    const elenco = this._elencoAnni();
    this._anniMenu = elenco;
    const salvato = this._annoUtente;
    if (config.selettore_anno !== false && typeof salvato === "number" &&
        !istanze.some((item) => item.anno === salvato)) {
      // A saved year without a sensor is used only after the list of this student confirms it.
      if (!this._anniConfermati && !this._anniServer.length) {
        const entity = this._sensoreVoti();
        return entity ? { entity, anno: salvato, daConfermare: true } : { anno: salvato, nonDisponibile: true };
      }
      // The stored value stays: a later list can contain the year again.
      if (!elenco.some((item) => item.anno === salvato)) this._annoUtente = ANNO_AUTO;
    }
    const target = this._annoRichiesto(elenco);
    const daIstanza = target !== null && istanze.some((item) => item.anno === target);
    const nelRegistro = target !== null && elenco.some((item) => item.anno === target);
    // Configured starting year and list of the register not known yet: the request is sent,
    // also when the menu is off. The server validates it.
    const annoFisso = target !== null && target === annoInizio(config.anno_scolastico) &&
      (config.selettore_anno === false || this._annoUtente === null);
    const provaRemota = !nelRegistro && annoFisso && this._anniServer.length === 0;
    if (target !== null && !daIstanza && !nelRegistro && !provaRemota) {
      return { anno: target, nonDisponibile: true };
    }
    const anno = target === null ? istanze[0].anno : target;
    const remoto = !istanze.some((item) => item.anno === anno);
    const stati = this._hass.states;
    const filtro = String(config.account || config.studente || "").toLowerCase();
    const annoSensore = (ent) => annoInizio(ent && ent.attributes && ent.attributes.anno);
    let entity = null;
    if (!remoto) {
      entity = config.voti && annoSensore(stati[config.voti]) === anno ? stati[config.voti] : null;
      if (!entity && (!config.voti || filtro)) {
        const mio = filtroStudente(this._hass, filtro);
        const id = Object.keys(stati).find((chiave) =>
          sensoreDiTipo(chiave, "voti") &&
          mio(chiave) && annoSensore(stati[chiave]) === anno);
        entity = id ? stati[id] : null;
      }
    } else {
      // Anno senza istanza: serve un sensore Voti qualsiasi dello stesso account.
      entity = this._sensoreVoti();
    }
    return entity ? { entity, anno, remoto } : { anno, nonDisponibile: true };
  }

  /** Grades sensor of this card, for a request about a year without its own sensor. */
  _sensoreVoti() {
    const config = this._config || {};
    const stati = this._hass.states;
    if (config.voti && stati[config.voti]) return stati[config.voti];
    if (this._sensoreElenco && stati[this._sensoreElenco]) return stati[this._sensoreElenco];
    const mio = filtroStudente(this._hass, config.account || config.studente);
    const id = Object.keys(stati).find((chiave) => sensoreDiTipo(chiave, "voti") && mio(chiave));
    return id ? stati[id] : null;
  }

  /** Menu a tendina dell'anno, vuoto se c'e' un solo anno o se e' disattivato. */
  _htmlSelettore() {
    // L'elenco si ricalcola a ogni disegno: la risposta del server porta anni nuovi
    // dopo che la card ha gia' scelto cosa mostrare.
    this._anniMenu = this._elencoAnni();
    if (this._config.selettore_anno === false || !this._anniMenu.length) return "";
    const oggi = annoDelGiorno(this._oggi());
    const automatico = this._annoAutomatico(this._anniMenu);
    // Senza scelta dell'utente il menu mostra l'anno che la card usa davvero.
    const fisso = annoInizio(this._config.anno_scolastico);
    const scelto = this._annoUtente === ANNO_AUTO || (this._annoUtente === null && fisso === null)
      ? "auto"
      : String(this._annoUtente === null ? fisso : this._annoUtente);
    const mancante = scelto !== "auto" && !this._anniMenu.some((x) => String(x.anno) === scelto);
    // One year needs no menu, unless the card shows another year: the menu is the way back.
    if (this._anniMenu.length < 2 && !mancante) return "";
    const voci = [
      `<option value="auto" ${scelto === "auto" ? "selected" : ""}>Automatico (${automatico !== null ? annoEtichetta(automatico) : "-"})</option>`,
      ...this._anniMenu.map(({ anno, etichetta }) =>
        `<option value="${anno}" ${scelto === String(anno) ? "selected" : ""}>${etichetta}${anno === oggi ? " · in corso" : ""}</option>`),
    ];
    if (mancante) {
      voci.push(`<option value="${scelto}" selected>${annoEtichetta(Number(scelto))}</option>`);
    }
    return `<select class="selanno" aria-label="Anno scolastico">${voci.join("")}</select>`;
  }

  _agganciaSelettore() {
    const menu = this.shadowRoot.querySelector(".selanno");
    if (!menu) return;
    menu.addEventListener("change", () => {
      const anno = menu.value === "auto" ? ANNO_AUTO : Number(menu.value);
      this._annoUtente = anno;
      salvaAnno(this._chiaveAnno(), anno);
      this._impronta = null;
      this._richiesta = null;
      this._datiEntita = null;
      if (this._hass) this.hass = this._hass;
    });
  }

  /** View of the tab that has the keyboard focus, or null. */
  _schedaAFuoco() {
    const attivo = this.shadowRoot.activeElement;
    return (attivo && attivo.dataset && attivo.dataset.vista) || null;
  }

  /** True when the user did not move the focus to another element. */
  _fuocoLibero() {
    return !this.shadowRoot.activeElement &&
      (!document.activeElement || document.activeElement === document.body);
  }

  _mostraMessaggio(testo, conSelettore = false) {
    this._schedaSospesa = this._schedaAFuoco() || this._schedaSospesa;
    this._giorno = this._oggi();
    const selettore = conSelettore ? this._htmlSelettore() : "";
    const testa = selettore
      ? `<div class="testa"><h2 class="titolo">${this._esc(this._config.titolo !== undefined ? this._config.titolo : this._nome)}</h2>${selettore}</div>`
      : "";
    this.shadowRoot.innerHTML = `<style>${STILE}</style><div class="cvv">${testa}<div class="vuoto" role="status">${this._esc(testo)}</div></div>`;
    this._sincronizzaAvviso();
    this._agganciaSelettore();
  }

  /** Trova le entità dell'integrazione, filtrando per `account` se indicato. */
  _entita() {
    const cfg = this._config || {};
    const stati = (this._hass && this._hass.states) || {};
    const mio = filtroStudente(this._hass, cfg.account || cfg.studente);

    const cerca = (tipo, esplicita) => {
      if (esplicita) return stati[esplicita];
      for (const id of Object.keys(stati)) {
        if (!sensoreDiTipo(id, tipo)) continue;
        if (!mio(id)) continue;
        return stati[id];
      }
      return undefined;
    };

    return {
      media: cerca("media", cfg.media),
      voti: cerca("voti", cfg.voti),
      bacheca: cerca("bacheca", cfg.bacheca),
      agenda: cerca("agenda", cfg.agenda),
      note: cerca("note", cfg.note),
      scrutini: cerca("scrutini", cfg.scrutini),
      colloqui: cerca("colloqui", cfg.colloqui),
      assenze: cerca("assenze_e_ritardi", cfg.assenze),
    };
  }

  /**
   * Sensors of the fallback without the card data command. Only the year attribute
   * proves the school year. A sensor without this proof, or of another account, stays out.
   */
  _entitaAnno(anno, riferimento) {
    const cfg = this._config || {};
    const stati = (this._hass && this._hass.states) || {};
    const filtro = String(cfg.account || cfg.studente || "").toLowerCase();
    const idRif = riferimento.entity_id;
    const account = studenteDaId(idRif) || filtro;
    const dispositivo = (id) => (((this._hass && this._hass.entities) || {})[id] || {}).device_id;
    const stessoAccount = (id) => {
      if (id === idRif) return true;
      // The device decides first: two accounts can have the same student name.
      const conto = accountDi(this._hass, id);
      const contoRif = accountDi(this._hass, idRif);
      if (conto && contoRif) return conto === contoRif;
      const studente = studenteDaId(id);
      if (studente && account) return studente === account;
      const disp = dispositivo(id);
      return Boolean(disp) && disp === dispositivo(idRif);
    };
    // Sorted ids: the order of the states does not change the result.
    const ids = Object.keys(stati).sort();
    // Without a configured account, more than one account makes the selection uncertain.
    const incerto = !filtro && !cfg.voti &&
      ids.some((id) => sensoreDiTipo(id, "voti") && !stessoAccount(id));
    const valido = (id) => Boolean(stati[id]) && stessoAccount(id) &&
      annoInizio(stati[id].attributes && stati[id].attributes.anno) === anno;
    const cerca = (tipo, esplicita) => {
      if (incerto) return undefined;
      const id = esplicita
        ? [esplicita].find(valido)
        : ids.find((chiave) => sensoreDiTipo(chiave, tipo) && valido(chiave));
      return id ? stati[id] : undefined;
    };
    return {
      media: cerca("media", cfg.media),
      voti: cerca("voti", cfg.voti),
      bacheca: cerca("bacheca", cfg.bacheca),
      agenda: cerca("agenda", cfg.agenda),
      note: cerca("note", cfg.note),
      scrutini: cerca("scrutini", cfg.scrutini),
      colloqui: cerca("colloqui", cfg.colloqui),
      assenze: cerca("assenze_e_ritardi", cfg.assenze),
    };
  }

  get _anima() {
    return this._config.animazioni !== false;
  }

  /** Scrolls only the tab row, so that the selected tab is in view. The page does not move. */
  _scorriAllaScheda() {
    const riga = this.shadowRoot.querySelector(".tabs");
    const scheda = this.shadowRoot.querySelector(".tab.attivo");
    if (!riga || !scheda) return;
    // .tabs has position: relative, thus offsetLeft starts at the edge of the row
    const inizio = scheda.offsetLeft;
    const fine = inizio + scheda.offsetWidth;
    if (inizio < riga.scrollLeft) riga.scrollLeft = inizio;
    else if (fine > riga.scrollLeft + riga.clientWidth) riga.scrollLeft = fine - riga.clientWidth;
  }

  _disegna(ent) {
    this._giorno = this._oggi();
    const singola = this._config.vista && this._config.vista !== "combo";
    const viste = singola ? VISTE.filter((v) => v.id === this._config.vista) : VISTE;
    if (!this._vista || !viste.some((v) => v.id === this._vista)) this._vista = viste[0].id;

    const titolo =
      this._config.titolo !== undefined ? this._config.titolo : this._nomeStudente(ent);
    const anno = this._attr(ent.media, "anno") || this._attr(ent.voti, "anno") || "";
    const selettore = this._htmlSelettore();
    // Dati dell'anno concluso sotto un menu che indica un altro anno: si scrive l'anno dei dati.
    const mostrato = annoInizio(anno);
    const diverso = mostrato !== null && mostrato !== this._annoRichiesto(this._anniMenu);

    const corpi = {
      medie: () => this._vistaMedie(ent),
      voti: () => this._vistaVoti(ent),
      bacheca: () => this._vistaBacheca(ent),
      agenda: () => this._vistaAgenda(ent),
      note: () => this._vistaNote(ent),
      scrutini: () => this._vistaScrutini(ent),
      compiti: () => this._vistaAgenda(ent, true),
      assenze: () => this._vistaAssenze(ent),
      colloqui: () => this._vistaColloqui(ent),
    };
    const verso =
      this._direzione > 0 ? "da-destra" : this._direzione < 0 ? "da-sinistra" : "";
    // the new markup removes the focused tab: find it before and focus it again after
    const aFuoco = this._schedaAFuoco() || (this._fuocoLibero() ? this._schedaSospesa : null);
    this._schedaSospesa = null;
    // the new markup also sets the scroll position of the tab row to zero
    const riga = this.shadowRoot.querySelector(".tabs");
    const scorrimento = riga ? riga.scrollLeft : 0;
    const mostraScelta = !riga || this._vista !== this._vistaDisegnata;
    this._vistaDisegnata = this._vista;

    this.shadowRoot.innerHTML = `
      <style>${STILE}</style>
      <div class="cvv ${this._anima ? "anima" : ""}">
        ${
          titolo || selettore
            ? `<div class="testa">
                 <h2 class="titolo">${this._esc(titolo)}</h2>
                 ${selettore}${anno && (!selettore || diverso) ? `<span class="anno">${this._esc(anno)}</span>` : ""}
               </div>`
            : ""
        }
        ${
          viste.length > 1
            ? `<div class="tabs" role="tablist" aria-label="Viste">${viste
                .map((v) => {
                  const attiva = v.id === this._vista;
                  return `<button type="button" class="tab ${attiva ? "attivo" : ""}" data-vista="${v.id}"
                       role="tab" id="scheda-${v.id}" aria-controls="pannello-vista"
                       aria-selected="${attiva}" tabindex="${attiva ? 0 : -1}"
                       aria-label="${this._nomeScheda(v, ent)}">
                       <span class="glifo" aria-hidden="true">${v.icona}</span><span class="etichetta">${v.nome}</span>${this._contatore(v.id, ent)}
                     </button>`;
                })
                .join("")}</div>`
            : ""
        }
        ${this._htmlAggiornamento()}
        <div class="corpo ${verso}"${
          viste.length > 1
            ? ` role="tabpanel" id="pannello-vista" aria-labelledby="scheda-${this._vista}" tabindex="0"`
            : ""
        }>${corpi[this._vista]()}</div>
        ${this._config.versione ? `<div class="versione">card v${VERSIONE}</div>` : ""}
      </div>
      <dialog class="dettaglio"></dialog>`;

    this._sincronizzaAvviso();
    this._agganciaSelettore();
    const mostraVista = (id) => {
      if (id === this._vista) return;  // già qui: niente da rifare
      const prima = viste.findIndex((v) => v.id === this._vista);
      const dopo = viste.findIndex((v) => v.id === id);
      this._direzione = dopo > prima ? 1 : -1;
      this._vista = id;
      this._azzeraAperte();
      this._disegna(this._datiEntita || this._entita());
    };
    const scheda = (id) =>
      [...this.shadowRoot.querySelectorAll(".tab")].find((t) => t.dataset.vista === id);
    this.shadowRoot.querySelectorAll(".tab").forEach((b) => {
      // Arrow keys, Home and End select a tab. Enter and Space click the button.
      b.addEventListener("keydown", (evento) => {
        if (evento.altKey || evento.ctrlKey || evento.metaKey || evento.shiftKey) return;
        const qui = viste.findIndex((v) => v.id === b.dataset.vista);
        const arrivo = {
          ArrowLeft: qui - 1, ArrowRight: qui + 1, Home: 0, End: viste.length - 1,
        }[evento.key];
        if (arrivo === undefined) return;
        evento.preventDefault();
        const id = viste[(arrivo + viste.length) % viste.length].id;
        mostraVista(id);
        // without a new draw (Home on the first tab) the selected tab can be out of view
        this._scorriAllaScheda();
      });
      b.addEventListener("click", () => mostraVista(b.dataset.vista));
    });
    // a redraw with new data must not scroll the page
    const daFocalizzare = aFuoco && scheda(this._vista);
    if (daFocalizzare) daFocalizzare.focus({ preventScroll: true });
    const nuovaRiga = this.shadowRoot.querySelector(".tabs");
    if (nuovaRiga) nuovaRiga.scrollLeft = scorrimento;
    // new data for the same view keeps the position that the user selected
    if (mostraScelta) this._scorriAllaScheda();
    this.shadowRoot.querySelectorAll("[data-espandi]").forEach((b) =>
      b.addEventListener("click", () => {
        // espansione in place: ridisegnare tutto farebbe ripartire le animazioni
        const k = b.dataset.chiave;
        const aperto = this._espansi.has(k);
        aperto ? this._espansi.delete(k) : this._espansi.add(k);
        const box = b.closest(".com");
        const testo = box && box.querySelector(".testo");
        if (testo) {
          if (aperto) testo.textContent = testo.dataset.corto;
          // data-html è HTML ricostruito da _comunicazioneHtml, non quello del registro
          else if (testo.dataset.html !== undefined) testo.innerHTML = testo.dataset.html;
          else testo.textContent = testo.dataset.lungo;
          b.textContent = aperto ? "Leggi tutto" : "Riduci";
        }
      })
    );
    this.shadowRoot.querySelectorAll("[data-colloquio]").forEach((b) =>
      b.addEventListener("click", () => {
        // apre o chiude i dettagli sul posto: ridisegnare farebbe ripartire le animazioni
        const k = b.dataset.chiave;
        const aperto = this._espansi.has(k);
        aperto ? this._espansi.delete(k) : this._espansi.add(k);
        b.setAttribute("aria-expanded", String(!aperto));
        const dettagli = b.parentElement && b.parentElement.querySelector(".dettagli");
        if (dettagli) dettagli.hidden = aperto;
        const link = !aperto && dettagli && dettagli.querySelector(".link-riunione");
        if (link) this._caricaLinkColloquio(link, ent);
      })
    );
    this._caricaLinkAperti(ent);
    this.shadowRoot.querySelectorAll("[data-apri-colloquio]").forEach((b) =>
      b.addEventListener("click", () => {
        // il link è già verificato da _linkColloqui; si apre una pagina, non si invia nulla
        const url = this._linkColloqui(b.dataset.apriColloquio);
        window.open(url, "_blank", "noopener,noreferrer");
      })
    );
    this.shadowRoot.querySelectorAll("[data-nota]").forEach((b) =>
      b.addEventListener("click", () => this._leggiNota(b.dataset.nota, ent))
    );
    this.shadowRoot.querySelectorAll("[data-materia]").forEach((b) =>
      b.addEventListener("click", () => this._apriMateria(b.dataset.materia, ent))
    );
    this.shadowRoot.querySelectorAll("[data-filtro]").forEach((b) =>
      b.addEventListener("click", () => {
        this._soloNonLette = !this._soloNonLette;
        this._aperteOra.clear();
        this._direzione = 0;
        this._disegna(this._datiEntita || this._entita());
      })
    );
    this.shadowRoot.querySelectorAll("[data-sotto]").forEach((b) =>
      b.addEventListener("click", () => {
        if (b.dataset.sotto === this._sottoNota) return;
        this._sottoNota = b.dataset.sotto;
        this._direzione = 0;
        this._disegna(this._datiEntita || this._entita());
      })
    );
    this.shadowRoot.querySelectorAll("[data-azione]").forEach((b) =>
      b.addEventListener("click", async () => {
        const azione = b.dataset.azione;
        const originale = b.textContent;
        const bersaglio = bersaglioAzione(b.dataset.entry);
        b.disabled = true;
        b.textContent = "Attendere…";
        let esito = "Fatto.";
        const config = this._config;
        const contesto = this._contesto;
        try {
          if (azione === "testi") {
            this._esitoTesti = null;
            const risposta = await this._hass.callService(
              "cvv_dashboard",
              "carica_testi_bacheca",
              bersaglio,
              undefined,
              true,
              true
            );
            const dati = (risposta && risposta.response) || {};
            const messaggio = dati.errori
              ? "Caricamento dei testi non riuscito."
              : dati.scartate
                ? "Caricamento dei testi parziale: il portale ha inviato dati non validi."
                : "";
            if (messaggio) {
              esito = dati.errori ? "Errore." : "Parziale.";
              // the card can draw again: the message stays above the notices
              if (contesto === this._contesto) {
                this._esitoTesti = { entry: b.dataset.entry, messaggio };
                this._disegna(this._datiEntita || this._entita());
              }
            }
          } else {
            await this._hass.callService("cvv_dashboard", "aggiorna", bersaglio);
          }
          // after a change of student the answer belongs to another card
          if (config === this._config) this._ricaricaAnno(bersaglio, contesto !== this._contesto);
        } catch (err) {
          esito = "Errore.";
          console.error("cvv-dashboard-card:", err);
        }
        // il pulsante va comunque riabilitato: se l'operazione non cambia nulla
        // la card non viene ridisegnata e resterebbe bloccata sui puntini
        b.textContent = esito;
        setTimeout(() => {
          b.disabled = false;
          b.textContent = originale;
        }, 1500);
      })
    );
    this.shadowRoot.querySelectorAll("[data-leggi]").forEach((b) =>
      b.addEventListener("click", async () => {
        b.disabled = true;
        b.textContent = "Apertura…";
        // prima della chiamata: il servizio aggiorna i sensori e la card si
        // ridisegna prima che la risposta arrivi; la comunicazione, ormai letta,
        // non deve sparire dal filtro "solo da leggere" prima di poterla leggere
        const aperta = chiaveAperta(b.dataset.entry, b.dataset.anno, b.dataset.leggi);
        this._aperteOra.add(aperta);
        const config = this._config;
        const contesto = this._contesto;
        const bersaglio = bersaglioAzione(b.dataset.entry);
        // the same ID can exist in two school years, also on a configured year
        if (b.dataset.anno) bersaglio.anno = Number(b.dataset.anno);
        try {
          // returnResponse: il testo torna qui e viene mostrato subito
          const esito = await this._hass.callService(
            "cvv_dashboard",
            "leggi_comunicazione",
            { pub_id: String(b.dataset.leggi), ...bersaglio },
            undefined,
            false,
            true
          );
          if (contesto !== this._contesto) {
            // the user left this context: only refresh its data, without a loading message
            if (config === this._config) this._ricaricaAnno(bersaglio, true);
            return;
          }
          const testo = esito && esito.response && esito.response.testo;
          const box = b.closest(".com");
          if (box) {
            box.classList.remove("nuova");
            const tag = box.querySelector(".tag.nuovo");
            if (tag) tag.remove();
          }
          if (testo && box) {
            const div = document.createElement("div");
            div.className = "testo";
            const ricco = this._comunicazioneHtml(testo, this._paginaServer(ent.bacheca));
            if (ricco) div.innerHTML = ricco.html;
            else div.textContent = testo;
            // un testo già caricato va sostituito, con il suo «Leggi tutto»
            const anteprima = box.querySelector(".testo");
            if (anteprima) {
              const espandi = box.querySelector("[data-espandi]");
              if (espandi) espandi.remove();
              anteprima.replaceWith(div);
            } else box.insertBefore(div, b);
            b.remove();
          } else if (box && box.querySelector(".testo")) {
            b.remove();
          } else {
            b.textContent = "Nessun testo.";
          }
          this._ricaricaAnno(bersaglio);
        } catch (err) {
          console.error("cvv-dashboard-card:", err);
          if (contesto !== this._contesto) return;
          this._aperteOra.delete(aperta);
          b.textContent = "Errore.";
          b.disabled = false;
        }
      })
    );
  }

  /** Dopo un servizio, richiede di nuovo i dati dell'anno caricato su richiesta. */
  _ricaricaAnno(bersaglio, silenziosa = false) {
    // un anno caricato su richiesta non ha sensori: nessun cambio di stato
    // avvisa la card, quindi i dati si richiedono qui
    if (bersaglio.anno === undefined || this._annoLink !== bersaglio.anno) return;
    this._impronta = null;
    this._richiesta = null;
    this._ripresa = silenziosa;
    this.hass = this._hass;
    this._ripresa = false;
  }

  /** Finestra con tutti i voti di una materia. */
  _apriMateria(materia, ent) {
    const dialogo = this.shadowRoot.querySelector("dialog.dettaglio");
    if (!dialogo) return;

    const voti = (this._attr(ent.voti, "items", []) || []).filter(
      (v) => v.materia === materia
    );
    const media = (this._attr(ent.media, "per_materia", []) || []).find(
      (m) => m.materia === materia
    );

    const righe = voti.length
      ? voti
          .map(
            (v) => `<div class="dett-riga">
              <span class="d">${this._esc(v.data || "")}</span>
              <span class="v" style="background:${this._colore(
                v.negativo ? 0 : v.valore
              )}">${this._esc(v.voto)}</span>
              <span class="t">${this._esc(v.tipo || "")}${
              v.periodo ? ` · ${this._esc(v.periodo)}` : ""
            }${v.in_media === false ? " · Fuori media" : ""}</span>
            </div>`
          )
          .join("")
      : `<div class="vuoto">Nessun voto per questa materia.</div>`;

    dialogo.innerHTML = `
      <button class="dett-chiudi" aria-label="Chiudi">&times;</button>
      <div class="dett-testa">
        <h3>${this._esc(this._capo(materia))}</h3>
        ${
          media
            ? `<span class="dett-media" style="color:${this._colore(
                valoreMedia(media.media))}">${this._numero(valoreMedia(media.media))}</span>`
            : ""
        }
      </div>
      <div class="dett-corpo">
        ${
          media
            ? `<div class="anno" style="padding:10px 0 4px">${media.voti} voti${
                media.insufficienze ? ` · ${media.insufficienze} insufficienze` : ""
              }</div>`
            : ""
        }
        ${righe}
      </div>`;

    dialogo.querySelector(".dett-chiudi").addEventListener("click", () => dialogo.close());
    // click sullo sfondo (fuori dal riquadro) = chiudi
    dialogo.addEventListener("click", (e) => {
      if (e.target === dialogo) dialogo.close();
    });
    dialogo.showModal();
  }

  _nomeStudente(ent) {
    if (this._nome) return this._nome;
    const e = ent.media || ent.voti || ent.bacheca || ent.agenda;
    if (!e) return "CVV Dashboard";
    const nome = (e.attributes.friendly_name || "").replace(
      /\s*(media|voti|bacheca|agenda|file docenti|note)\s*/gi,
      " "
    );
    return nome.trim() || "CVV Dashboard";
  }

  /** Number of records of a view that need an action, and the words for that action. */
  _daSegnalare(vista, ent) {
    if (vista === "bacheca") {
      return [parseInt(ent.bacheca && ent.bacheca.state, 10), "da leggere"];
    }
    // solo le note ancora da leggere: il totale non è una novità da segnalare
    if (vista === "note") {
      const lette = (this._attr(ent.note, "items", []) || []).filter(
        (n) => n.letta === false && n.chiave && this._noteLette.has(n.chiave)).length;
      return [this._attr(ent.note, "da_leggere", 0) - lette, "da leggere"];
    }
    if (vista === "assenze") {
      return [this._attr(ent.assenze, "da_giustificare", 0), "da giustificare"];
    }
    return [0, ""];
  }

  _contatore(vista, ent) {
    const [numero] = this._daSegnalare(vista, ent);
    return numero > 0 ? ` <span class="tag nuovo">${numero}</span>` : "";
  }

  /** Accessible name of a tab: the view name, then the count when there is one. */
  _nomeScheda(vista, ent) {
    const [numero, azione] = this._daSegnalare(vista.id, ent);
    return this._esc(numero > 0 ? `${vista.nome}, ${numero} ${azione}` : vista.nome);
  }

  /**
   * Keys of the expandable rows of one list: row type, account entry, student, school year,
   * row ID and row content. Two rows can have the same ID, so the content separates them.
   * A key never uses the position of the row in the list.
   */
  _chiaviRighe(tipo, fonte) {
    const proprietario = [
      tipo,
      this._attr(fonte, "entry_id", ""),
      this._config.account || this._config.studente || "",
      (fonte && fonte.entity_id) || "",
      this._attr(fonte, "anno_inizio", this._annoContesto),
    ];
    // equal rows get their own key; their order among them has no effect
    const uguali = new Map();
    return (id, contenuto) => {
      const testo = JSON.stringify([id ? String(id) : null, contenuto]);
      const numero = uguali.get(testo) || 0;
      uguali.set(testo, numero + 1);
      return JSON.stringify([...proprietario, testo, numero]);
    };
  }

  _attr(entita, nome, def) {
    return entita && entita.attributes[nome] !== undefined
      ? entita.attributes[nome]
      : def;
  }

  /** A missing or unavailable sensor has no current data, also with old attributes. */
  _nonDisponibile(entita) {
    return !entita || entita.state === "unavailable";
  }

  /**
   * Stato di una sezione. "conservato": la lettura e' fallita e i dati sono di una
   * lettura precedente. "errore": la lettura e' fallita e non ci sono dati buoni,
   * oppure il sensore manca o non e' disponibile.
   */
  _statoSezione(entita) {
    const stato = this._attr(entita, "stato_dati", "ok");
    const errore = stato === "errore" || this._nonDisponibile(entita);
    const avviso = errore
      ? `<div class="avviso-dati" role="status">Aggiornamento non riuscito: questi dati possono non essere aggiornati.</div>`
      : stato === "conservato" ? INFO_CONSERVATO : "";
    return { errore, avviso };
  }

  // ----------------------------------------------------------------- medie

  /** Cerchio pieno: la circonferenza fa da righello, l'arco si ferma alla media. */
  _cerchio(media, d, max) {
    const n = valoreMedia(media);
    const frazione = n === null ? 0 : Math.max(0, Math.min(1, n / max));
    const spessore = Math.max(7, d * 0.075);
    const r = (d - spessore) / 2;
    const giro = 2 * Math.PI * r;
    const colore = this._colore(n);

    return `
      <div class="cerchio" style="width:${d}px;height:${d}px">
        <svg width="${d}" height="${d}">
          <circle class="traccia" cx="${d / 2}" cy="${d / 2}" r="${r}"
                  fill="none" stroke-width="${spessore}"/>
          <circle class="arco" cx="${d / 2}" cy="${d / 2}" r="${r}" fill="none"
                  stroke="${colore}" stroke-width="${spessore}" stroke-linecap="round"
                  stroke-dasharray="${giro}"
                  stroke-dashoffset="${giro * (1 - frazione)}"
                  style="--vuoto:${giro}"/>
        </svg>
        <div class="dentro">
          <span class="num" style="font-size:${d * 0.3}px;color:${colore}">${
      this._numero(n)
    }</span>
          <span class="eti" style="font-size:${Math.max(9, d * 0.068)}px">media</span>
        </div>
      </div>`;
  }

  /**
   * Stato dei voti: avviso per i dati non attuali e testo per la vista vuota.
   * `necessari`: i sensori senza i quali la vista non puo' confermare un elenco vuoto.
   */
  _statoVoti(ent, necessari) {
    const stato = this._attr(ent.voti, "stato_dati") || this._attr(ent.media, "stato_dati");
    // a sensor that the view does not need counts only when it is present
    const fallito = stato === "errore" ||
      [ent.voti, ent.media].some((e) => e && this._nonDisponibile(e));
    const errore = fallito || necessari.some((e) => this._nonDisponibile(e));
    return {
      avviso: fallito
        ? `<div class="avviso-dati" role="status">Aggiornamento dei voti non riuscito: questi dati possono non essere aggiornati.</div>`
        : stato === "conservato" ? INFO_CONSERVATO : "",
      nonDisponibile: errore
        ? `<div class="vuoto">Voti non disponibili. Verifica la connessione al portale ClasseViva.</div>`
        : "",
    };
  }

  _vistaMedie(ent) {
    const media = ent.media ? ent.media.state : null;
    const periodi = this._attr(ent.media, "per_periodo", {}) || {};
    const materie = this._attr(ent.media, "per_materia", []) || [];
    const { avviso, nonDisponibile } = this._statoVoti(ent, [ent.media]);
    if (valoreMedia(media) === null && !materie.length)
      return nonDisponibile ||
        `${avviso}<div class="vuoto">Nessuna media disponibile per questo anno.</div>`;

    const d = parseFloat(this._config.dimensione) || 170;
    const max = parseFloat(this._config.massimo) || 10;
    const layout = String(this._config.layout || "auto");
    const disposizione =
      layout === "orizzontale" ? "riga" : layout === "verticale" ? "" : "auto";
    const mostraPeriodi = this._config.periodi !== false;

    const nVoti = (this._attr(ent.voti, "items", []) || []).length;
    const insuff = this._attr(ent.voti, "insufficienze", 0);

    const cerchio = `
      ${this._cerchio(media, d, max)}
      ${
        nVoti
          ? `<div class="cerchio-sotto sotto" style="font-size:${Math.max(
              11,
              d * 0.075
            )}px;text-align:center;color:var(--secondary-text-color)">
               ${nVoti} voti${insuff ? ` · ${insuff} insufficienze` : ""}
             </div>`
          : ""
      }`;

    const voci = Object.entries(periodi);
    const linee =
      mostraPeriodi && voci.length
        ? `<div class="linee">${voci
            .map(([nome, val], i) => {
              const v = valoreMedia(val);
              const perc = Math.max(0, Math.min(100, (v / max) * 100));
              return `<div class="linea">
                <div class="cap">
                  <span class="nome">${this._esc(this._sigla(nome))}</span>
                  <span class="val" style="color:${this._colore(v)}">${this._numero(v)}</span>
                </div>
                <div class="pista">
                  <span style="--w:${perc}%;--ritardo:${0.35 + i * 0.12}s;background:${this._colore(
                v
              )}"></span>
                </div>
              </div>`;
            })
            .join("")}</div>`
        : "";

    return `${avviso}<div class="medie ${disposizione}">
      <div class="blocco-cerchio">${cerchio}</div>
      ${linee}
    </div>`;
  }

  // ------------------------------------------------------------------ voti

  _vistaVoti(ent) {
    const media = ent.media ? ent.media.state : null;
    const materie = this._attr(ent.media, "per_materia", []) || [];
    const voti = this._attr(ent.voti, "items", []) || [];
    const { avviso, nonDisponibile } = this._statoVoti(ent, [ent.voti, ent.media]);
    if (!materie.length && !voti.length)
      return nonDisponibile ||
        `${avviso}<div class="vuoto">Nessun voto disponibile per questo anno.</div>`;

    const max = parseFloat(this._config.massimo) || 10;
    const insuff = this._attr(ent.voti, "insufficienze", 0);

    const testa = valoreMedia(media) !== null
      ? `<div class="sommario">
           ${this._cerchio(media, 100, max)}
           <div class="d">
             <strong>Media generale</strong>
             <span>${voti.length} ${voti.length === 1 ? "voto" : "voti"}${
          insuff ? ` · ${insuff} insufficienze` : ""
        }</span>
           </div>
         </div>`
      : "";

    const elenco = materie
      .map((m, i) => {
        const valore = valoreMedia(m.media);
        const perc = Math.max(0, Math.min(100, (valore / max) * 100));
        return `<div class="materia">
          <div class="riga">
            <button class="nome" data-materia="${this._esc(m.materia)}"
                    title="Vedi tutti i voti di ${this._esc(m.materia)}">${this._esc(
          this._capo(m.materia)
        )}</button>
            <span class="val" style="color:${this._colore(valore)}">${this._numero(
          valore
        )}${
          m.insufficienze
            ? ` <span class="tag insuff" title="${m.insufficienze} voti insufficienti su ${m.voti}">${m.insufficienze} insuff.</span>`
            : ` <span class="tag pulita" title="${m.voti} voti, nessuna insufficienza">${m.voti} ${
                m.voti === 1 ? "voto" : "voti"
              }</span>`
        }</span>
          </div>
          <div class="pista">
            <span style="--w:${perc}%;--ritardo:${i * 0.045}s;background:${this._colore(
          valore
        )}"></span>
          </div>
        </div>`;
      })
      .join("");

    const dataBreve = (d) => {
      const m = /^\d{4}-(\d{2})-(\d{2})/.exec(d || "");
      return m ? `${m[2]}/${m[1]}` : String(d || "").slice(5);
    };
    // data della prima lettura: solo se valida, altrimenti nessun testo
    const ricevuto = (d) => {
      const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(d || ""));
      return m ? ` [Voto ricevuto il: ${m[3]}/${m[2]}/${m[1]}]` : "";
    };
    const recenti = [...voti]
      .sort((a, b) => String(b.data || "").localeCompare(String(a.data || "")))
      .slice(0, 14)
      .map((v, i) => {
        const materia = this._esc(this._capo(v.materia));
        return `<div class="voto-riga" style="--ritardo:${i * 0.035}s" title="${materia} · ${this._esc(
          v.tipo || ""
        )}"><span class="voto" style="background:${this._colore(
          v.negativo ? 0 : v.valore
        )}">${this._esc(v.voto)}<small>${this._esc(
          dataBreve(v.data)
        )}</small></span><span class="voto-materia">${materia}${this._esc(
          ricevuto(v.ricevuto_il)
        )}</span></div>`;
      })
      .join("");

    return `${avviso}${testa}${elenco}
      ${recenti ? `<h4 class="sez">Ultimi voti</h4><div class="voti">${recenti}</div>` : ""}`;
  }

  // --------------------------------------------------------------- bacheca

  _vistaBacheca(ent) {
    const items = this._attr(ent.bacheca, "items", []) || [];
    // the config entry of the student that owns these notices
    const entryId = this._attr(ent.bacheca, "entry_id", "") || "";
    // the school year of the displayed rows; a plain sensor holds all years and has none
    const annoRighe = this._attr(ent.bacheca, "anno_inizio", null);
    const datoAnno = Number.isInteger(annoRighe) ? ` data-anno="${annoRighe}"` : "";
    const aggiorna = `<button class="chip" data-azione="aggiorna" data-entry="${this._esc(entryId)}" title="Rileggi subito i dati da ClasseViva">↻ Aggiorna</button>`;
    // a failed read or a missing sensor never counts as a confirmed empty list
    const { errore, avviso } = this._statoSezione(ent.bacheca);
    if (!items.length) {
      // without the entry the action would update every account
      const barraVuota = entryId ? `<div class="barra-azioni">${aggiorna}</div>` : "";
      const messaggio = errore ? "Comunicazioni non disponibili." : "Nessuna comunicazione.";
      return `${errore ? "" : avviso}${barraVuota}<div class="vuoto">${messaggio}</div>`;
    }
    const totale = this._attr(ent.bacheca, "totale", items.length);
    // letto null: stato sconosciuto, non conta come da leggere ma si puo' aprire
    const daLeggere = items.filter((c) => c.letto === false).length;
    // il portale restituisce il testo solo delle comunicazioni ancora in corso:
    // per quelle in archivio l'unica via è "Apri", che le segna come lette.
    // Il conteggio viene dall'integrazione: conta i testi mancanti e quelli in cache.
    const daCaricare = this._attr(ent.bacheca, "testi_da_caricare", 0);

    const esitoTesti = this._esitoTesti && this._esitoTesti.entry === entryId
      ? `<div class="avviso" role="status">${this._esc(this._esitoTesti.messaggio)}</div>`
      : "";

    const barra = `${avviso}${esitoTesti}<div class="barra-azioni">
      <button class="chip ${this._soloNonLette ? "acceso" : ""}" data-filtro="nonlette">
        Solo da leggere${daLeggere ? ` (${daLeggere})` : ""}
      </button>
      ${
        daCaricare
          ? `<button class="chip" data-azione="testi" data-entry="${this._esc(entryId)}" title="Scarica i testi mancanti o aggiorna quelli salvati, senza segnarli come letti">
               Carica ${this._esc(daCaricare)} testi
             </button>`
          : ""
      }
      ${aggiorna}
    </div>`;

    const chiaveRiga = this._chiaviRighe("comunicazione", ent.bacheca);
    const riga = (c, i) => {
      // no text here: it loads later; no download address: it can change
      const chiave = chiaveRiga(c.pub_id, [
        c.data, c.titolo, c.valida_fino, (c.allegati || []).map((a) => a.nome),
      ]);
      const aperto = this._espansi.has(chiave);
      const ricco = this._comunicazioneHtml(c.testo, this._paginaServer(ent.bacheca));
      const testo = ricco ? ricco.piano : c.testo || "";
      const lungo = testo.length > 180 || c.troncato;
      const corto = lungo ? testo.slice(0, 180) + "…" : testo;
      return `<div class="com ${c.letto === false ? "nuova" : ""}" style="--ritardo:${Math.min(
        i * 0.04,
        0.4
      )}s">
        <div class="cap">
          <span class="data">${this._esc(c.data || "")}</span>
          <span class="tit">${this._esc(this._capo(c.titolo))}</span>
          ${c.attiva ? `<span class="tag viva">in corso</span>` : ""}
          ${c.letto === false ? `<span class="tag nuovo">da leggere</span>` : ""}
        </div>
        ${
          testo
            ? `<div class="testo" data-corto="${this._esc(corto)}" data-lungo="${this._esc(
                testo
              )}"${ricco ? ` data-html="${this._esc(ricco.html)}"` : ""}>${
                // un testo breve e completo tiene i link anche senza espansione
                ricco && (aperto || !lungo) ? ricco.html : this._esc(aperto ? testo : corto)
              }</div>`
            : ""
        }
        ${
          lungo
            ? `<button class="apri" data-chiave="${this._esc(chiave)}" data-espandi="${this._esc(c.pub_id ?? "")}">${
                aperto ? "Riduci" : "Leggi tutto"
              }</button>`
            : ""
        }
        ${
          c.letto !== true
            ? `<button class="apri" data-entry="${this._esc(
                entryId
              )}" data-leggi="${this._esc(c.pub_id)}"${datoAnno}>${
                testo ? "Segna come letta" : "Apri (la segna come letta)"
              }</button>`
            : ""
        }
        ${(c.allegati || [])
          .map(
            (a) =>
              `<a class="file" href="${a.download_url}" target="_blank" rel="noopener">📎 ${this._esc(
                a.nome
              )}</a>`
          )
          .join("")}
      </div>`;
    };

    // le comunicazioni appena aperte restano nell'elenco finche' non si cambia filtro,
    // vista, studente o anno
    const visibili = this._soloNonLette
      ? items.filter((c) => c.letto === false ||
          this._aperteOra.has(chiaveAperta(entryId, annoRighe, c.pub_id)))
      : items;
    if (!visibili.length)
      return `${barra}<div class="vuoto">Nessuna comunicazione da leggere.</div>`;

    const attive = visibili.filter((c) => c.attiva);
    const vecchie = visibili.filter((c) => !c.attiva);
    return `${barra}
      ${attive.length ? attive.map(riga).join("") : ""}
      ${
        vecchie.length
          ? `<h4 class="sez">Archivio · ${visibili.length} di ${totale}</h4>${vecchie
              .map(riga)
              .join("")}`
          : ""
      }`;
  }

  // ------------------------------------------------------------ annotazioni

  /** Annotazioni, con le letture confermate dal portale in questa pagina. */
  _elencoNote(ent) {
    return (this._attr(ent.note, "items", []) || []).map((n) =>
      n.chiave && this._noteLette.has(n.chiave)
        ? { ...n, letta: true, appenaLetta: true, testo: this._noteLette.get(n.chiave) || n.testo }
        : n
    );
  }

  /** Chiede di aprire una nota: solo dopo un clic, perché registra la presa visione. */
  async _leggiNota(chiave, ent) {
    const entita = (ent.note && ent.note.entity_id) || this._entitaCard;
    const stato = this._noteStato.get(chiave);
    if (!this._hass || !entita || !chiave || (stato && stato.attesa)) return;
    this._noteStato.set(chiave, { attesa: true });
    const ridisegna = () => {
      if (!this._datiEntita) return;  // dati in caricamento: li disegna la risposta
      this._direzione = 0;
      this._disegna(this._datiEntita);
    };
    const anno = this._annoLink;
    ridisegna();
    // the key belongs to one student and year: other data never change for its answer
    const presente = () =>
      this._elencoNote(this._datiEntita || {}).some((n) => n.chiave === chiave);

    let risposta;
    try {
      risposta = await this._hass.callWS({
        type: "cvv_dashboard/read_note",
        entity_id: entita,
        note_key: chiave,
        ...(anno !== null && anno !== undefined ? { anno } : {}),
      });
    } catch (err) {
      console.error("cvv-dashboard-card:", err);
      // questi errori arrivano prima di qualunque richiesta al registro
      const nonInviata = err && ["unauthorized", "unknown_command", "entry_not_loaded",
        "entity_not_found", "invalid_format"].includes(err.code);
      risposta = { esito: nonInviata ? "errore" : "incerta" };
    }

    const esito = risposta && risposta.esito;
    if (esito !== "letta") {
      this._noteStato.set(chiave, { messaggio: ESITI_NOTA[esito] || ESITI_NOTA.errore });
      if (presente()) ridisegna();
      return;
    }
    const testo = typeof risposta.testo === "string" ? risposta.testo : "";
    this._noteStato.delete(chiave);
    this._noteLette.set(chiave, testo);
    if (!presente()) return;
    ridisegna();
    if (!testo) {
      // lettura confermata senza testo: si ricaricano i dati già riletti dal server
      this._impronta = null;
      this._richiesta = null;
      this.hass = this._hass;
    }
  }

  _vistaNote(ent) {
    const tutte = this._elencoNote(ent);
    // a failed read never counts as a confirmed empty list
    const { errore, avviso: nonAggiornate } = this._statoSezione(ent.note);
    if (!tutte.length)
      return errore
        ? `<div class="vuoto">Annotazioni non disponibili.</div>`
        : `${nonAggiornate}<div class="vuoto">Nessuna nota né annotazione.</div>`;

    if (!this._sottoNota) this._sottoNota = SOTTO_NOTE[0].id;
    const conta = (id) => tutte.filter((n) => n.categoria === id).length;

    const sotto = `<div class="sottomenu">${SOTTO_NOTE.map(
      (v) =>
        `<button class="chip ${v.id === this._sottoNota ? "acceso" : ""}" data-sotto="${v.id}">
           ${v.nome} <span class="pill">${conta(v.id)}</span>
         </button>`
    ).join("")}</div>`;

    const elenco = tutte.filter((n) => n.categoria === this._sottoNota);
    if (!elenco.length)
      return `${nonAggiornate}${sotto}<div class="vuoto">Nessuna voce in questa categoria.</div>`;

    const righe = elenco
      .map(
        // niente pallino a sinistra: qui la targhetta colorata basta a distinguere
        (n, i) => {
          // il pulsante c'è solo se il server sa identificare la nota
          const apribile = n.letta === false && Boolean(n.chiave);
          const stato = (apribile && this._noteStato.get(n.chiave)) || {};
          let targhetta = "";
          if (apribile) {
            targhetta = `<button type="button" class="tag nuovo leggi-nota"
                data-nota="${this._esc(n.chiave)}" aria-describedby="avviso-nota-${i}"
                title="Scarica la nota e registra la presa visione su ClasseViva"
                ${stato.attesa ? `disabled aria-busy="true"` : ""}>${stato.attesa ? "apertura…" : "da leggere"}</button>`;
          } else if (n.letta === false) {
            targhetta = `<span class="tag nuovo">da leggere</span>`;
          }
          let avviso = "";
          if (apribile) {
            avviso = `<div class="avviso" id="avviso-nota-${i}" role="status">${this._esc(
              stato.messaggio || AVVISO_NOTA)}</div>`;
          } else if (n.letta === false && !n.testo) {
            avviso = `<div class="avviso">Testo non ancora visibile: sul registro va aperta,
                   e aprendola viene registrata la presa visione.</div>`;
          } else if (!n.testo) {
            avviso = `<div class="avviso">${
              n.appenaLetta ? "Presa visione registrata. " : ""}Testo non disponibile.</div>`;
          }
          return `<div class="com" style="--ritardo:${Math.min(i * 0.04, 0.4)}s">
          <div class="cap">
            <span class="data">${this._esc(n.data || "")}</span>
            <span class="tit">${this._esc(this._nomeProprio(n.autore))}</span>
            ${targhetta}
            <span class="tag ${
              n.categoria === "disciplinare" || n.richiamo ? "nuovo" : ""
            }">${this._esc(n.tipo || "")}</span>
          </div>
          ${n.testo ? `<div class="testo">${this._esc(n.testo)}</div>` : ""}
          ${avviso}
        </div>`;
        }
      )
      .join("");
    return `${nonAggiornate}${sotto}${righe}`;
  }

  // --------------------------------------------------------------- scrutini

  _vistaScrutini(ent) {
    const items = this._attr(ent.scrutini, "items", []) || [];
    // a failed read never counts as a confirmed empty list
    const { errore, avviso } = this._statoSezione(ent.scrutini);
    if (!items.length)
      return errore
        ? `<div class="vuoto">Scrutini non disponibili.</div>`
        : `${avviso}<div class="vuoto">Nessun documento di scrutinio pubblicato.</div>`;

    return avviso + items
      .map(
        (d, i) => `<div class="com" style="--ritardo:${i * 0.06}s">
          <div class="cap">
            <span class="tit">${this._esc(this._capo(d.descrizione))}</span>
            ${d.periodo ? `<span class="tag">${this._esc(d.periodo)}</span>` : ""}
            ${d.anno ? `<span class="data">a.s. ${this._esc(d.anno)}</span>` : ""}
          </div>
          <a class="file" href="${d.download_url}" target="_blank" rel="noopener">
            ${d.tipo === "pagina" ? "📄 Apri" : "📄 Scarica il PDF"}
          </a>
          ${
            d.presa_visione_richiesta
              ? `<div class="avviso">Aprendolo da qui la presa visione non viene registrata: per confermarla serve il portale ClasseViva.</div>`
              : ""
          }
        </div>`
      )
      .join("");
  }

  // --------------------------------------------------------------- assenze

  /** Assenze, ritardi e uscite, in sola lettura: nessun comando per giustificare. */
  _vistaAssenze(ent) {
    if (!ent.assenze) return `<div class="vuoto">Assenze non disponibili.</div>`;
    const items = [...(this._attr(ent.assenze, "items", []) || [])].sort((a, b) => {
      const c = String(b.data || "").localeCompare(String(a.data || ""));
      if (c) return c;
      const [oraA, minutiA] = oraOrdine(a.ora);
      const [oraB, minutiB] = oraOrdine(b.ora);
      return oraB - oraA || minutiB - minutiA;
    });
    // a failed read never counts as a confirmed empty list
    const { errore, avviso } = this._statoSezione(ent.assenze);
    if (!items.length)
      return errore
        ? `<div class="vuoto">Assenze non disponibili.</div>`
        : `${avviso}<div class="vuoto">Nessuna assenza, ritardo o uscita per questo anno scolastico.</div>`;
    const tipi = { assenza: "Assenza", ritardo: "Ritardo", uscita: "Uscita" };
    return avviso + items
      .map((a, i) => {
        const d = new Date((a.data || "") + "T00:00:00");
        const giorno = isNaN(d)
          ? a.data || ""
          : d.toLocaleDateString("it-IT", { weekday: "short", day: "numeric", month: "short" });
        // only the booleans are a confirmed state
        const [classe, stato] =
          a.giustificata === true
            ? ["giustificata", "✔ Giustificata"]
            : a.giustificata === false
              ? ["da-giustificare", "✖ Da giustificare"]
              : ["non-confermata", "? Stato non confermato"];
        return `<div class="assenza ${classe}" style="--ritardo:${Math.min(i * 0.04, 0.4)}s">
          <span class="data">${this._esc(giorno)}</span>
          <span class="ora">${this._esc(a.ora || "")}</span>
          <span class="tit">${tipi[a.tipo] || "Evento"}</span>
          <span class="stato-assenza">${stato}</span>
          ${a.motivo ? `<span class="motivo">${this._esc(a.motivo)}</span>` : ""}
        </div>`;
      })
      .join("");
  }

  // --------------------------------------------------------------- colloqui

  /** Pagina iniziale del server configurato; un valore non previsto usa quello .eu. */
  _paginaServer(entita) {
    const server = this._attr(entita, "server", "");
    return `https://${server === "web.spaggiari.sm" ? server : "web.spaggiari.eu"}/`;
  }

  /** Link della pagina ufficiale: solo https su un dominio ClasseViva, altrimenti `base`. */
  _linkColloqui(link, base = "https://web.spaggiari.eu/") {
    const m = /^https:\/\/([a-z0-9.-]+)(?::443)?(?:[/?#][^\s"'<>]*)?$/i.exec(String(link || ""));
    return m && /(^|\.)(spaggiari\.eu|spaggiari\.sm|classeviva\.it)$/i.test(m[1]) ? m[0] : base;
  }

  /** Link di riunione: solo http o https con un host, altrimenti stringa vuota. */
  _linkRiunione(link) {
    const testo = String(link || "");
    if (!/^https?:\/\/[^\s"'<>]+$/i.test(testo)) return "";
    try {
      return new URL(testo).hostname ? testo : "";
    } catch (e) {
      return "";
    }
  }

  /**
   * Toglie dalla fine di un indirizzo la punteggiatura della frase. Le parentesi
   * restano se sono bilanciate; "!" e "?" restano dentro una query o un frammento.
   */
  _fineIndirizzo(url) {
    let fine = url;
    while (fine) {
      const c = fine[fine.length - 1];
      const prima = fine.slice(0, -1);
      const conta = (s, x) => s.split(x).length - 1;
      let togli = false;
      if (".,;:".includes(c)) togli = true;
      else if (c === ")") togli = conta(fine, ")") > conta(fine, "(");
      else if (c === "]") togli = conta(fine, "]") > conta(fine, "[");
      else if (c === "!" || c === "?") togli = !/[?#]/.test(prima);
      if (!togli) break;
      fine = prima;
    }
    return fine;
  }

  /**
   * Testo di un messaggio come nodi DOM: il testo resta testo, solo gli indirizzi
   * http/https validi diventano link. Mai innerHTML, mai apertura automatica.
   */
  _nodiMessaggio(testo) {
    const frammento = document.createDocumentFragment();
    const cerca = /https?:\/\/[^\s<>"']+/gi;
    let ultimo = 0;
    let m;
    while ((m = cerca.exec(testo)) !== null) {
      const grezzo = this._fineIndirizzo(m[0]);
      const url = this._linkRiunione(grezzo);
      if (!url) continue;
      if (m.index > ultimo) frammento.appendChild(document.createTextNode(testo.slice(ultimo, m.index)));
      const a = document.createElement("a");
      a.href = url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = url;
      a.addEventListener("click", (ev) => ev.stopPropagation());
      frammento.appendChild(a);
      ultimo = m.index + grezzo.length;
      cerca.lastIndex = ultimo;
    }
    if (ultimo < testo.length) frammento.appendChild(document.createTextNode(testo.slice(ultimo)));
    return frammento;
  }

  /** Dopo un nuovo disegno le righe già aperte hanno un contenitore vuoto: chiede di nuovo il link. */
  _caricaLinkAperti(ent) {
    this.shadowRoot
      .querySelectorAll(".dettagli:not([hidden]) .link-riunione")
      .forEach((box) => this._caricaLinkColloquio(box, ent));
  }

  /** Chiede al server il link di un colloquio prenotato, solo quando la riga si apre. */
  _caricaLinkColloquio(box, ent) {
    const id = box.dataset.talk;
    const entita = (ent.colloqui && ent.colloqui.entity_id) || this._entitaCard;
    if (!this._hass || !entita || !id || box.dataset.caricato) return;
    box.dataset.caricato = "1";
    const contesto = this._contesto;
    let chiamata;
    try {
      chiamata = Promise.resolve(
        this._hass.callWS({
          type: "cvv_dashboard/talk_link",
          entity_id: entita,
          talk_id: String(id),
          ...(this._annoLink !== null && this._annoLink !== undefined ? { anno: this._annoLink } : {}),
        })
      );
    } catch (err) {
      chiamata = Promise.reject(err);
    }
    chiamata
      .then((r) => {
        // an answer for a context that the user left changes nothing
        if (contesto !== this._contesto) return;
        const url = this._linkRiunione(r && r.link);
        if (url) {
          const a = document.createElement("a");
          a.href = url;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.textContent = "Apri il collegamento";
          box.appendChild(a);
        }
        const messaggi = r && Array.isArray(r.messages) ? r.messages : [];
        messaggi.forEach((m) => {
          const testo = m && typeof m.testo === "string" ? m.testo.trim() : "";
          if (!testo) return;
          const blocco = document.createElement("div");
          blocco.className = "messaggio-colloquio";
          const etichetta = document.createElement("strong");
          etichetta.textContent = m.da === "genitore" ? "Messaggio del genitore:" : "Messaggio del docente:";
          blocco.appendChild(etichetta);
          blocco.appendChild(document.createTextNode(" "));
          blocco.appendChild(this._nodiMessaggio(testo));
          box.appendChild(blocco);
        });
      })
      .catch(() => {
        delete box.dataset.caricato;
      });
  }

  /** Colloqui con i docenti, in sola lettura: nessun comando di prenotazione. */
  _vistaColloqui(ent) {
    const tutti = this._attr(ent.colloqui, "items", []) || [];
    const stato = this._attr(ent.colloqui, "stato_dati", "");
    // Stesso intervallo del server (fuso di Home Assistant): attributi `dal` e `al`.
    const primo = this._attr(ent.colloqui, "dal", "") || "";
    const ultimo = this._attr(ent.colloqui, "al", "") || "";
    const items = tutti
      .filter(
        (c) =>
          (c.stato === "prenotato" && !c.data) ||
          ((!primo || (c.data || "") >= primo) && (!ultimo || (c.data || "") <= ultimo))
      )
      .sort((a, b) =>
        // booked talks without a date go last
        (a.data ? 0 : 1) - (b.data ? 0 : 1) ||
        `${a.data || ""} ${a.ora_inizio || ""}`.localeCompare(`${b.data || ""} ${b.ora_inizio || ""}`)
      );
    // saved rows stay visible after a failed read, but they are not current
    const assente = this._nonDisponibile(ent.colloqui);
    const vecchi = assente || stato === "errore" || stato === "errore_dati" || stato === "conservato";
    const datiErrati = stato === "errore_dati" || this._attr(ent.colloqui, "causa", "") === "errore_dati";
    const causa = datiErrati
      ? "Errore dati: la risposta dei colloqui non è riconosciuta."
      : "Aggiornamento non riuscito.";
    // retained rows keep the cause of an unrecognized answer, without warning style
    const avviso = stato === "conservato" && !assente
      ? INFO_CONSERVATO + (datiErrati
        ? `<div class="info-dati">La risposta dei colloqui non è riconosciuta.</div>`
        : "")
      : vecchi
        ? `<div class="avviso-colloqui" role="status">${causa} Questi dati possono non essere aggiornati.</div>`
        : "";
    if (!items.length) {
      if (stato === "errore")
        return `<div class="vuoto">Colloqui non disponibili.</div>`;
      if (stato === "errore_dati")
        return `<div class="vuoto">Errore dati: la risposta dei colloqui non è riconosciuta.</div>`;
      if (stato === "non_disponibile")
        return `<div class="vuoto">Funzione non disponibile per questo account.</div>`;
      if (assente)
        return `<div class="vuoto">Colloqui non disponibili.</div>`;
      const vuoto = `<div class="vuoto">Nessun colloquio disponibile nei prossimi 28 giorni.</div>`;
      return `${avviso}${vuoto}`;
    }

    const chiaveRiga = this._chiaviRighe("colloquio", ent.colloqui);
    const riga = (c, i) => {
      const d = new Date((c.data || "") + "T00:00:00");
      const giorno = isNaN(d)
        ? c.data || ""
        : d.toLocaleDateString("it-IT", { weekday: "short", day: "numeric", month: "short" });
      // a lone time gets a label: it must not look like the other end or a full range
      const ora = c.ora_inizio && c.ora_fine
        ? `${c.ora_inizio}–${c.ora_fine}`
        : c.ora_inizio ? `Inizio ${c.ora_inizio}` : c.ora_fine ? `Fine ${c.ora_fine}` : "";
      const prenotato = c.stato === "prenotato";
      if (prenotato) {
        // booked talk: the row opens its details; the meeting link is never in the
        // entity attributes, it is asked to the server when the row opens
        const modo = { distanza: "a distanza", presenza: "in presenza" }[c.modalita] || "";
        const campi = [
          ["Docente", c.docente], ["Materia", c.materia], ["Data", c.data ? giorno : ""],
          ["Orario", ora], ["Luogo", c.aula], ["Modalità", modo],
        ].filter(([, v]) => v);
        const parziale = c.dati === "parziali";
        const stato = `<span class="stato-colloquio">Prenotato${parziale ? " (dati parziali)" : ""}${vecchi ? " (non aggiornato)" : ""}</span>`;
        const stile = `style="--ritardo:${Math.min(i * 0.04, 0.4)}s"`;
        const titolo = [c.docente, c.materia].filter(Boolean).join(" – ");
        const chiave = chiaveRiga(c.id, [
          c.frame_id, c.docente, c.materia, c.data, c.ora_inizio, c.ora_fine, c.aula, c.modalita, c.dati,
        ]);
        const aperto = this._espansi.has(chiave);
        const righe = campi
          .map(([k, v]) => `<div><strong>${k}:</strong> ${this._esc(v)}</div>`)
          .join("");
        const link = (c.ha_link || c.ha_messaggi) && c.id ? `<div class="link-riunione" data-talk="${this._esc(c.id)}"></div>` : "";
        return `<div class="colloquio prenotato" ${stile}>
          <button class="riga-colloquio" data-chiave="${this._esc(chiave)}" data-colloquio="${this._esc(c.id || "")}" aria-expanded="${aperto}">
            <span class="data">${this._esc(giorno)}</span><span class="ora">${this._esc(ora)}</span>
            <span class="tit">${this._esc(titolo)}</span>${stato}</button>
          <div class="dettagli"${aperto ? "" : " hidden"}>${righe}${link}</div></div>`;
      }
      const corpo = `<span class="data">${this._esc(giorno)}</span>
          <span class="ora">${this._esc(ora)}</span>
          <span class="tit">${this._esc([c.docente, c.materia].filter(Boolean).join(" – "))}</span>
          <span class="stato-colloquio">${vecchi ? "Non aggiornato" : "Disponibile"}</span>`;
      // sola lettura: il bottone apre la pagina ufficiale nel browser, nessuna scrittura
      return `<div class="colloquio" style="--ritardo:${Math.min(i * 0.04, 0.4)}s">
        <button class="riga-colloquio" data-apri-colloquio="${this._esc(this._linkColloqui(c.link, this._paginaServer(ent.colloqui)))}">${corpo}</button></div>`;
    };
    return avviso + items.map(riga).join("");
  }

  // ---------------------------------------------------------------- agenda

  _vistaAgenda(ent, soloCompiti = false) {
    const agenda = this._attr(ent.agenda, "items", []) || [];
    const compitiCard = this._attr(ent.compiti, "items", null);
    // a failed read or a missing or unavailable sensor never counts as current data
    const fonte = soloCompiti && Array.isArray(compitiCard) ? ent.compiti : ent.agenda;
    const stato = this._attr(fonte, "stato_dati");
    const errore = stato === "errore" || this._nonDisponibile(fonte);
    // Agenda: only today and later days, in ascending order. The date is read
    // at each render, so it is always the current date in the Home Assistant time
    // zone. A school year that is already over keeps all its days.
    const oggi = this._oggi();
    const annoVisto = annoInizio(this._attr(ent.media, "anno") || this._attr(ent.voti, "anno"));
    const annoPassato = annoVisto !== null && annoVisto < annoDelGiorno(oggi);
    const compiti = Array.isArray(compitiCard)
      ? compitiCard
      : agenda.filter((e) => (e.tipo || "").toLowerCase().startsWith("compiti"));
    // "errore" with rows: the rows are from the current read, but it is not complete.
    const incompleto = stato === "errore" && !this._nonDisponibile(fonte)
      && (soloCompiti ? compiti : agenda).length > 0;
    const testoAvviso = incompleto
      ? "Lettura non completa: questi dati possono essere incompleti."
      : errore
        ? "Aggiornamento non riuscito: questi dati possono non essere aggiornati."
        : "";
    const avviso = testoAvviso
      ? `<div class="avviso-dati" role="status">${testoAvviso}</div>`
      : stato === "conservato" ? INFO_CONSERVATO : "";
    // A start value that is not a text counts as absent.
    const inizio = (e) => (typeof e.inizio === "string" ? e.inizio : "");
    const items = soloCompiti
      ? compiti.filter((e) => inizio(e).slice(0, 10) >= oggi)
      : agenda.filter((e) => annoPassato || inizio(e).slice(0, 10) >= oggi);
    if (!items.length) {
      const testo = incompleto
        ? `Nessun ${soloCompiti ? "compito" : "evento"} da oggi in poi nei dati letti.`
        : errore
          ? `${soloCompiti ? "Compiti non disponibili" : "Agenda non disponibile"}. Verifica la connessione al portale ClasseViva.`
          : soloCompiti
            ? "Nessun compito con scadenza da oggi in poi."
            : "Nessun evento in agenda.";
      return `${errore && !incompleto ? "" : avviso}<div class="vuoto">${testo}</div>`;
    }

    const perGiorno = {};
    items.forEach((e) => {
      const g = inizio(e).slice(0, 10);
      (perGiorno[g] = perGiorno[g] || []).push(e);
    });

    // The sensor sends the newest events first: order the events of each day by time.
    Object.values(perGiorno).forEach((lista) =>
      lista.sort((a, b) => inizio(a).localeCompare(inizio(b)))
    );

    const giorni = Object.keys(perGiorno).sort();

    return avviso + giorni
      .map((g, i) => {
        const d = new Date(g + "T00:00:00");
        const etichetta = isNaN(d)
          ? g
          : d.toLocaleDateString("it-IT", {
              weekday: "long",
              day: "numeric",
              month: "long",
            });
        const righe = perGiorno[g]
          .map((e) => {
            const compiti = (e.tipo || "").toLowerCase().startsWith("compiti");
            const ora = inizio(e).slice(11, 16);
            const pubblicato = giornoValido(e.pubblicato);
            const dataPubblicazione = pubblicato
              ? new Date(`${pubblicato}T00:00:00`).toLocaleDateString("it-IT")
              : "";
            const dettaglioCompito = soloCompiti
              ? [
                  e.autore ? `<small>Docente: ${this._esc(e.autore)}</small>` : "",
                  dataPubblicazione
                    ? `<small>Pubblicato: ${this._esc(dataPubblicazione)}</small>`
                    : "",
                  e.completato === true ? "<small>Completato</small>" : "",
                ].join("")
              : "";
            return `<div class="ev">
              <div class="pallino" style="background:${compiti ? GIALLO : AZZURRO}"></div>
              <span class="ora">${ora || "—"}</span>
              <span class="cosa">${this._esc(this._nomeProprio(e.materia || e.autore || "") || this._capo(e.materia || e.autore || ""))}
                <small>${this._esc(e.note || "")}</small>${dettaglioCompito}</span>
            </div>`;
          })
          .join("");
        return `<div class="giorno" style="--ritardo:${Math.min(
          i * 0.05,
          0.4
        )}s"><h4>${etichetta}</h4>${righe}</div>`;
      })
      .join("");
  }

  // ----------------------------------------------------------------- utili

  /** Colore interpolato sulla scala: niente salto secco fra 5.9 e 6.0. */
  _colore(valore) {
    const v = parseFloat(valore);
    if (isNaN(v)) return "var(--secondary-text-color)";
    if (v <= SCALA[0].v) return SCALA[0].c;
    for (let i = 1; i < SCALA.length; i++) {
      if (v <= SCALA[i].v) {
        const a = SCALA[i - 1];
        const b = SCALA[i];
        const t = (v - a.v) / (b.v - a.v);
        return this._mescola(a.c, b.c, t);
      }
    }
    return SCALA[SCALA.length - 1].c;
  }

  _mescola(c1, c2, t) {
    const n = (c) => [1, 3, 5].map((i) => parseInt(c.substr(i, 2), 16));
    const [r1, g1, b1] = n(c1);
    const [r2, g2, b2] = n(c2);
    const m = (a, b) => Math.round(a + (b - a) * t);
    return `rgb(${m(r1, r2)},${m(g1, g2)},${m(b1, b2)})`;
  }

  /** Prima lettera maiuscola: il registro scrive le materie tutte minuscole. */
  _capo(testo) {
    const t = String(testo || "").trim();
    if (!t) return "";
    return t.charAt(0).toUpperCase() + t.slice(1);
  }

  /** Nomi propri: il registro li scrive tutti maiuscoli ("MARIO ROSSI").
   *  Interviene solo se il testo e' effettivamente in maiuscolo, per non
   *  rovinare quello gia' scritto normalmente. Le particelle restano minuscole. */
  _nomeProprio(testo) {
    const t = String(testo || "").trim();
    if (!t || t !== t.toUpperCase()) return t;
    const particelle = new Set([
      "di", "de", "del", "della", "dello", "dei", "degli", "delle",
      "da", "dal", "e", "ed", "la", "lo", "il", "in", "su", "per",
    ]);
    return t
      .toLowerCase()
      .split(/(\s+)/)
      .map((pezzo, i) => {
        if (!pezzo.trim()) return pezzo;
        if (i > 0 && particelle.has(pezzo)) return pezzo;
        // maiuscola anche dopo un apostrofo: "d'amico mario" -> "D'Amico Mario"
        return pezzo.replace(/(^|['’-])(\p{L})/gu, (_, pre, lettera) => pre + lettera.toUpperCase());
      })
      .join("");
  }

  _numero(v) {
    const n = parseFloat(v);
    if (isNaN(n)) return "—";
    return n.toFixed(2).replace(/0$/, "").replace(/\.$/, "");
  }

  _sigla(periodo) {
    // forma corta: l'etichetta sta su una riga anche nelle card strette
    const m = String(periodo).match(/\d/);
    if (!m) return String(periodo).slice(0, 12);
    const testo = String(periodo).toLowerCase();
    let tipo = "periodo";
    if (testo.includes("inter")) tipo = "interq.";
    else if (testo.includes("quadri")) tipo = "quad.";
    else if (testo.includes("trime")) tipo = "trim.";
    else if (testo.includes("penta")) tipo = "pent.";
    return `${m[0]}° ${tipo}`;
  }

  _esc(s) {
    return String(s === undefined || s === null ? "" : s).replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
    );
  }

  /**
   * Alcune comunicazioni arrivano dal registro come HTML non interpretato.
   * Se il testo comincia con un tag lo si converte in un testo formattato;
   * gli altri restano com'erano. Ritorna { html, piano } oppure null.
   *
   * Il risultato è ricostruito da zero: del codice originale restano solo il
   * testo (escapato), il grassetto, il corsivo, gli a capo, gli elenchi e i
   * link http/https. Script, stili, attributi e link javascript: spariscono.
   */
  _comunicazioneHtml(testo, base = "https://web.spaggiari.eu/") {
    if (!/^\s*<(?:!doctype\b|[a-z][a-z0-9-]*[\s/>])/i.test(String(testo || ""))) return null;
    const doc = new DOMParser().parseFromString(String(testo), "text/html");
    doc.querySelectorAll("script, style, template, iframe, object, embed, noscript").forEach((n) => n.remove());
    const blocchi = new Set(["DIV", "P", "UL", "OL", "LI", "TABLE", "TR", "SECTION",
      "ARTICLE", "HEADER", "FOOTER", "BLOCKQUOTE", "H1", "H2", "H3", "H4", "H5", "H6"]);
    const vai = (nodo) => {
      if (nodo.nodeType === Node.TEXT_NODE) return this._esc(nodo.nodeValue.replace(/\s+/g, " "));
      if (nodo.nodeType !== Node.ELEMENT_NODE) return "";
      const tag = nodo.tagName;
      if (tag === "BR") return "\n";
      let dentro = [...nodo.childNodes].map(vai).join("");
      if (tag === "STRONG" || tag === "B" || /^H[1-6]$/.test(tag)) dentro = `<strong>${dentro}</strong>`;
      else if (tag === "EM" || tag === "I") dentro = `<em>${dentro}</em>`;
      else if (tag === "LI") dentro = `• ${dentro}`;
      else if (tag === "A") {
        const href = nodo.getAttribute("href");
        if (!href) return dentro;
        let url = null;
        try {
          const u = new URL(href, base);
          if (u.protocol === "https:" || u.protocol === "http:") url = u.href;
          else if (u.protocol !== "mailto:") return "";  // javascript:, data: ... non servono qui
        } catch (e) {
          return dentro;
        }
        if (url) dentro = `<a href="${this._esc(url)}" target="_blank" rel="noopener noreferrer">${dentro}</a>`;
      }
      return blocchi.has(tag) ? `\n${dentro}\n` : dentro;
    };
    const html = vai(doc.body)
      .replace(/[ \t]*\n[ \t]*/g, "\n")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
    const piano = new DOMParser().parseFromString(html, "text/html").body.textContent;
    return html ? { html, piano } : null;
  }
}

class CvvDashboardCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
  }

  setConfig(config) {
    this._config = { ...(config || {}) };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this.shadowRoot || !this._config) return;
    const years = anniCard(this._hass, this._config.account || this._config.studente, this._config.voti);
    const current = annoInizio(this._config.anno_scolastico);
    // A configured year without a sensor stays in the list: the card still uses it.
    if (current !== null && !years.some((x) => x.anno === current)) {
      years.push({ anno: current, etichetta: `${annoEtichetta(current)} · configurato, non confermato` });
      years.sort((x, y) => y.anno - x.anno);
    }
    // Without the menu, and without a fixed year, the card uses the latest year of the sensors.
    const conMenu = this._config.selettore_anno !== false;
    const options = [
      `<option value="">Automatico (${conMenu ? "anno in corso, se disponibile" : "ultimo anno dei sensori Voti"})</option>`,
      ...years.map(({ anno, etichetta }) =>
        `<option value="${anno}" ${anno === current ? "selected" : ""}>${etichetta}</option>`
      ),
    ].join("");
    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; color: var(--primary-text-color); }
        label { display: block; font-size: .9rem; margin-bottom: 6px; }
        select { box-sizing: border-box; width: 100%; min-height: 42px; padding: 8px 12px;
          border: 1px solid var(--input-outlined-idle-border-color, var(--divider-color));
          border-radius: 8px; background: var(--card-background-color); color: inherit; font: inherit; }
        p { margin: 8px 0 0; color: var(--secondary-text-color); font-size: .8rem; }
        .sel { display: flex; align-items: center; gap: 8px; margin-top: 14px; font-size: .9rem; cursor: pointer; }
      </style>
      <label for="anno">Anno scolastico</label>
      <select id="anno" aria-label="Anno scolastico">${options}</select>
      <p>${conMenu
        ? "L'anno scelto qui è l'anno di partenza. La scelta fatta nel menu della card, anche Automatico, ha la precedenza e resta nel browser."
        : "Il menu è disattivato: la card usa solo l'anno scelto qui e ignora la scelta salvata nel browser."}</p>
      <p>Questo elenco mostra l'anno configurato e gli anni dei sensori Voti. La card può caricare anche altri anni del registro, senza un altro sensore: per impostarne uno, scrivi anno_scolastico in YAML.</p>
      <label class="sel"><input type="checkbox" id="sel" ${this._config.selettore_anno !== false ? "checked" : ""}>
        Mostra il menu per cambiare anno nella card</label>`;
    this.shadowRoot.querySelector("#sel").addEventListener("change", (event) => {
      const next = { ...this._config };
      if (event.target.checked) delete next.selettore_anno;
      else next.selettore_anno = false;
      this._config = next;
      // The Automatic label and the help depend on the menu.
      this._render();
      this.dispatchEvent(new CustomEvent("config-changed", {
        bubbles: true,
        composed: true,
        detail: { config: next },
      }));
    });
    this.shadowRoot.querySelector("#anno").addEventListener("change", (event) => {
      const next = { ...this._config };
      const startYear = event.target.value ? Number(event.target.value) : null;
      if (startYear) next.anno_scolastico = annoEtichetta(startYear);
      else delete next.anno_scolastico;
      this._config = next;
      this.dispatchEvent(new CustomEvent("config-changed", {
        bubbles: true,
        composed: true,
        detail: { config: next },
      }));
    });
  }
}

// Pagina a schermo intero per il menu laterale (panel_custom): una barra con un
// pulsante per ogni studente e, sotto, la card dello studente scelto.
const CHIAVE_STUDENTE = "cvv-dashboard-card-panel:studente";

class CvvDashboardCardPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._panel = null;
    this._narrow = false;
    this._card = null;
    this._studenti = [];
    this._vociStudenti = "";
    this._nomi = {};
    this._etichette = new Map();
    this._scelto = null;
    this._chiaveCard = null;
  }

  connectedCallback() {
    if (!this._card) {
      this.shadowRoot.innerHTML = `
        <style>
          :host { display: block; box-sizing: border-box; min-height: 100%;
                  background: var(--primary-background-color); color: var(--primary-text-color); }
          .barra { display: flex; align-items: center; gap: 8px; height: var(--header-height, 56px);
                   padding: 0 12px; box-sizing: border-box; overflow-x: auto; scrollbar-width: none;
                   background: var(--app-header-background-color, var(--card-background-color));
                   color: var(--app-header-text-color, var(--primary-text-color));
                   border-bottom: 1px solid var(--divider-color); }
          .barra::-webkit-scrollbar { display: none; }
          .menu { display: none; background: none; border: none; color: inherit; cursor: pointer;
                  font-size: 1.4rem; line-height: 1; padding: 8px 10px; border-radius: 8px; }
          .menu:hover { background: var(--secondary-background-color); }
          :host([narrow]) .menu { display: block; }
          .studenti { --pad: clamp(8px, 2.5vw, 18px); display: flex; gap: 2px; height: 100%; }
          .voce { display: flex; align-items: center; }
          .voce .avviso-aggiornamento { margin: 0 -10px 0 12px; }
          ${STILE_AVVISO}
          .studente { position: relative; display: flex; align-items: center; gap: 10px; background: none;
                      border: none; color: var(--secondary-text-color); cursor: pointer; padding: 0 var(--pad);
                      font: inherit; font-size: 1rem; white-space: nowrap;
                      transition: color .22s ease, background .22s ease; }
          .studente:hover { color: var(--primary-text-color); background: var(--secondary-background-color); }
          .studente.attivo { color: var(--primary-color); font-weight: 500; }
          .studente .iniziale { display: inline-flex; align-items: center; justify-content: center;
                                width: 28px; height: 28px; border-radius: 50%; font-size: .85rem;
                                font-weight: 600; background: var(--divider-color); color: inherit; }
          .studente.attivo .iniziale { background: var(--primary-color); color: var(--text-primary-color, #fff); }
          .studente.attivo::after { content: ""; position: absolute; left: var(--pad); right: var(--pad); bottom: 0;
                                    height: 3px; background: var(--primary-color); border-radius: 3px 3px 0 0; }
          .contenuto { padding: 16px; box-sizing: border-box; }
          cvv-dashboard-card { display: block; width: 100%; }
          .vuoto { color: var(--secondary-text-color); font-style: italic; padding: 16px; }
        </style>
        <div class="barra">
          <button class="menu" type="button" aria-label="Menu">☰</button>
          <div class="studenti" role="tablist"></div>
        </div>
        <div class="contenuto"></div>`;
      this._card = document.createElement("cvv-dashboard-card");
      this.shadowRoot.querySelector(".menu").addEventListener("click", () => {
        this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
      });
      this.shadowRoot.querySelector(".studenti").addEventListener("click", (e) => {
        const pulsante = e.target.closest("[data-studente]");
        if (pulsante) this._scegli(pulsante.dataset.studente);
      });
    }
    if (!this._aggiornaAvvisi) this._aggiornaAvvisi = () => this._sincronizzaAvvisi();
    avvisoAggiornamento.ascoltatori.add(this._aggiornaAvvisi);
    this._aggiorna();
  }

  disconnectedCallback() {
    if (this._aggiornaAvvisi) avvisoAggiornamento.ascoltatori.delete(this._aggiornaAvvisi);
  }

  set hass(hass) {
    this._hass = hass;
    avvisoAggiornamento.aggiorna(hass);
    this._aggiorna();
  }

  set panel(panel) {
    this._panel = panel;
    this._chiaveCard = null;
    this._studenti = [];
    this._vociStudenti = "";
    this._aggiorna();
  }

  set narrow(narrow) {
    this._narrow = Boolean(narrow);
    this.toggleAttribute("narrow", this._narrow);
  }

  get _config() {
    return (this._panel && this._panel.config) || {};
  }

  /**
   * Studenti ricavati dai sensori Voti; `studenti` nel config restringe e ordina l'elenco.
   * One entry for each account. Its value is the name from the entity ID when that name
   * selects this account, otherwise the account key from the device.
   */
  _elencaStudenti() {
    const hass = this._hass;
    const gruppi = new Map();
    for (const id of Object.keys(hass.states)) {
      const letto = leggiId(id);
      if (!letto || letto.tipo !== "voti") continue;
      const chiave = accountDi(hass, id);
      // without a device link, a suffixed ID has no safe owner
      if (!chiave && !letto.studente) continue;
      const nomeGruppo = chiave || letto.studente;
      const gruppo = gruppi.get(nomeGruppo) || { chiave, slug: new Set(), dispositivo: null };
      if (letto.studente) gruppo.slug.add(letto.studente);
      if (chiave) gruppo.dispositivo = hass.devices[hass.entities[id].device_id];
      gruppi.set(nomeGruppo, gruppo);
    }
    const voci = [...gruppi.values()].map((g) => {
      const slug = [...g.slug].sort().find((x) => !g.chiave || chiaveAccount(hass, x) === g.chiave);
      return { chiave: g.chiave, dispositivo: g.dispositivo, slug, valore: slug || g.chiave };
    });
    // the account that keeps the name comes first, so it also keeps the plain label
    voci.sort((a, b) => Number(!a.slug) - Number(!b.slug) || (a.valore < b.valore ? -1 : 1));
    const usate = new Map();
    for (const v of voci) {
      const etichetta = v.slug ? this._titoloDaSlug(v.slug) : this._nomeDispositivo(v.dispositivo) || v.chiave;
      const numero = (usate.get(etichetta) || 0) + 1;
      usate.set(etichetta, numero);
      v.etichetta = numero > 1 ? `${etichetta} ${numero}` : etichetta;
      v.ordine = v.slug || v.etichetta.toLowerCase();
    }
    voci.sort((a, b) => (a.ordine < b.ordine ? -1 : a.ordine > b.ordine ? 1 : 0));
    this._etichette = new Map(voci.map((v) => [v.valore, v.etichetta]));

    const scelti = this._config.studenti;
    this._nomi = {};
    if (Array.isArray(scelti) && scelti.length) {
      const voluti = scelti.map((s) => {
        const oggetto = s && typeof s === "object";
        const account = String((oggetto ? s.account : s) || "").toLowerCase();
        const chiave = chiaveAccount(hass, account);
        const voce = chiave && voci.find((v) => v.chiave === chiave);
        return { account: voce ? voce.valore : account, nome: oggetto ? s.nome : undefined };
      });
      for (const v of voluti) if (v.nome) this._nomi[v.account] = String(v.nome);
      return [...new Set(voluti.map((v) => v.account))].filter((a) => this._etichette.has(a));
    }
    return voci.map((v) => v.valore);
  }

  /** Device name without the integration name and the school year. */
  _nomeDispositivo(dispositivo) {
    const nome = String((dispositivo && (dispositivo.name_by_user || dispositivo.name)) || "");
    return nome.replace(/^CVV Dashboard /i, "").replace(/ \d{2}\/\d{2}$/, "").trim();
  }

  _titoloDaSlug(slug) {
    return slug.split("_").map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join(" ");
  }

  _etichetta(valore) {
    return this._nomi[valore] || this._etichette.get(valore) || this._titoloDaSlug(valore);
  }

  _aggiorna() {
    if (!this._card || !this._hass) return;
    const elenco = this._elencaStudenti();
    const voci = elenco.map((valore) => `${valore}:${this._etichetta(valore)}`).join("|");
    if (voci !== this._vociStudenti) {
      this._vociStudenti = voci;
      this._studenti = elenco;
      this._disegnaStudenti();
    }
    const contenuto = this.shadowRoot.querySelector(".contenuto");
    if (!elenco.length) {
      this._chiaveCard = null;
      contenuto.innerHTML = `<div class="vuoto">Nessuno studente CVV Dashboard trovato.</div>`;
      return;
    }
    if (!elenco.includes(this._scelto)) {
      let ricordato = null;
      try { ricordato = localStorage.getItem(CHIAVE_STUDENTE); } catch (e) { /* storage non disponibile */ }
      this._scelto = elenco.includes(ricordato) ? ricordato : elenco[0];
      this._segnaAttivo();
    }
    if (!this._card.isConnected) contenuto.replaceChildren(this._card);
    if (this._chiaveCard !== this._scelto) {
      const { studenti, ...resto } = this._config;
      try {
        this._card.setConfig({
          ...resto,
          account: this._scelto,
          chiave_anno: resto.chiave_anno || "pannello",
          titolo: resto.titolo !== undefined ? resto.titolo : this._etichetta(this._scelto),
        });
        this._chiaveCard = this._scelto;
      } catch (err) {
        contenuto.innerHTML = `<div class="vuoto"></div>`;
        contenuto.firstChild.textContent = err.message;
        this._chiaveCard = null;
        return;
      }
    }
    this._card.hass = this._hass;
  }

  _disegnaStudenti() {
    const contenitore = this.shadowRoot.querySelector(".studenti");
    contenitore.replaceChildren(...this._studenti.map((slug) => {
      const voce = document.createElement("div");
      voce.className = "voce";
      voce.setAttribute("role", "presentation");
      const b = document.createElement("button");
      b.type = "button";
      b.className = "studente";
      b.dataset.studente = slug;
      b.setAttribute("role", "tab");
      const nome = this._etichetta(slug);
      const iniziale = document.createElement("span");
      iniziale.className = "iniziale";
      iniziale.textContent = nome.charAt(0).toUpperCase();
      b.append(iniziale, nome);
      voce.append(b);
      return voce;
    }));
    this._sincronizzaAvvisi();
    this._segnaAttivo();
  }

  _sincronizzaAvvisi() {
    this.shadowRoot.querySelectorAll(".voce").forEach((v) => avvisoAggiornamento.sincronizza(v));
  }

  _segnaAttivo() {
    this.shadowRoot.querySelectorAll(".studente").forEach((b) => {
      const attivo = b.dataset.studente === this._scelto;
      b.classList.toggle("attivo", attivo);
      b.setAttribute("aria-selected", String(attivo));
    });
  }

  _scegli(slug) {
    if (slug === this._scelto) return;
    this._scelto = slug;
    try { localStorage.setItem(CHIAVE_STUDENTE, slug); } catch (e) { /* storage non disponibile */ }
    this._segnaAttivo();
    this._aggiorna();
  }
}

CvvDashboardCard.getConfigElement = () => document.createElement("cvv-dashboard-card-editor");

// Il file può essere caricato due volte (risorsa della dashboard e pagina nel menu
// laterale, con URL diversi): gli elementi si definiscono una volta sola.
if (!customElements.get("cvv-dashboard-card")) {
  customElements.define("cvv-dashboard-card", CvvDashboardCard);
  customElements.define("cvv-dashboard-card-editor", CvvDashboardCardEditor);
  customElements.define("cvv-dashboard-card-panel", CvvDashboardCardPanel);

  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "cvv-dashboard-card",
    name: "CVV Dashboard",
    description: "Medie, voti, bacheca, agenda e compiti del registro ClasseViva",
    preview: false,
  });

  console.info(
    `%c CVV-DASHBOARD-CARD %c v${VERSIONE} `,
    "background:#e53935;color:#fff;font-weight:bold",
    "background:#333;color:#fff"
  );
}
