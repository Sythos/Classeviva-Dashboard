// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Sythos <sythos@gmail.com>
// Author: Sythos <sythos@gmail.com>
//
// Tests of the card file with a small stub of the browser. Run: node --test tests/
// They do not replace a check in a real browser with Home Assistant.

import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const FILE = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  "..", "custom_components", "cvv_dashboard", "www", "cvv-dashboard-card.js"
);
const CODICE = fs.readFileSync(FILE, "utf8");

/** Contesto con un browser minimo. Ogni chiamata dà un contesto nuovo (cache fredda). */
function nuovoContesto() {
  const definiti = new Map();
  class Elemento {
    attachShadow() {
      this.shadowRoot = { innerHTML: "", querySelector: () => null, querySelectorAll: () => [] };
      return this.shadowRoot;
    }
    addEventListener(tipo, funzione) { (this.ascoltatori ||= {})[tipo] = funzione; }
    setAttribute(n, v) { (this.attributi ||= {})[n] = String(v); }
    getAttribute(n) { return (this.attributi || {})[n]; }
  }
  const navigazioni = [];
  const eventi = [];
  const finestra = { customCards: [], dispatchEvent: (e) => { eventi.push(e); return true; } };
  const contesto = {
    HTMLElement: Elemento,
    customElements: {
      get: (nome) => definiti.get(nome),
      define: (nome, classe) => {
        if (definiti.has(nome)) throw new Error(`doppia definizione: ${nome}`);
        definiti.set(nome, classe);
      },
    },
    window: finestra,
    history: { pushState: (stato, titolo, url) => navigazioni.push(url) },
    CustomEvent: class { constructor(tipo, init) { this.type = tipo; this.detail = init && init.detail; } },
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    document: { createElement: () => new Elemento(), addEventListener() {}, removeEventListener() {} },
    setInterval: () => 0,
    clearInterval() {},
    console: { info() {}, error() {}, warn() {}, log() {} },
  };
  vm.createContext(contesto);
  return { contesto, definiti, finestra, navigazioni, eventi };
}

function carica(contesto) {
  vm.runInContext(`(function () {\n${CODICE}\n})();`, contesto, { filename: FILE });
}

function sensoreVoti() {
  return {
    entity_id: "sensor.cvv_dashboard_mario_voti",
    state: "7",
    last_updated: "2026-10-01T10:00:00Z",
    attributes: { anno: "26/27" },
  };
}

function hassCon(callWS) {
  const voti = sensoreVoti();
  return { states: { [voti.entity_id]: voti }, callWS };
}

const RISPOSTA = { nome: "Mario", anno: 2026, anni: [2026], entita: {} };

test("the file defines the card, the editor and the panel once", () => {
  const { contesto, definiti, finestra } = nuovoContesto();
  carica(contesto);
  assert.deepEqual([...definiti.keys()].sort(), [
    "cvv-dashboard-card", "cvv-dashboard-card-editor", "cvv-dashboard-card-panel",
  ]);
  assert.equal(finestra.customCards.length, 1);
});

test("a second load of the file does not define the elements again", () => {
  const { contesto, definiti, finestra } = nuovoContesto();
  carica(contesto);
  assert.doesNotThrow(() => carica(contesto));
  assert.equal(definiti.size, 3);
  assert.equal(finestra.customCards.length, 1);
});

test("a hass object that arrives before setConfig does not throw", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  assert.doesNotThrow(() => { card.hass = { states: {} }; });
});

test("a hass object that arrives before setConfig is processed after setConfig", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.hass = hassCon(() => Promise.resolve(RISPOSTA));
  card.setConfig({});
  await new Promise((r) => setImmediate(r));
  assert.doesNotMatch(card.shadowRoot.innerHTML, /Caricamento anno/);
  assert.doesNotMatch(card.shadowRoot.innerHTML, /Dati dell(&#39;|')anno non disponibili/);
});

test("a hass object without states does not throw", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  assert.doesNotThrow(() => { card.hass = {}; });
});

test("a valid configuration is accepted", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  for (const vista of [undefined, "combo", "medie", "voti", "bacheca", "agenda", "note", "scrutini", "compiti"]) {
    assert.doesNotThrow(() => card.setConfig({ vista }));
  }
});

test("an invalid configuration still gives a clear error", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  assert.throws(() => card.setConfig({ vista: "xyz" }), /vista "xyz" non valida/);
});

test("a callWS that throws at once shows a message and the next update recovers", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});

  let pronta = false;
  const callWS = () => {
    if (!pronta) throw new Error("connessione non pronta");
    return Promise.resolve(RISPOSTA);
  };

  assert.doesNotThrow(() => { card.hass = hassCon(callWS); });
  await new Promise((r) => setImmediate(r));
  assert.match(card.shadowRoot.innerHTML, /Dati dell(&#39;|')anno non disponibili/);

  pronta = true;
  card.hass = hassCon(callWS);
  await new Promise((r) => setImmediate(r));
  assert.doesNotMatch(card.shadowRoot.innerHTML, /Dati dell(&#39;|')anno non disponibili/);
  assert.doesNotMatch(card.shadowRoot.innerHTML, /Caricamento anno/);
});

test("a rejected callWS shows a message and the next update recovers", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});

  let pronta = false;
  const callWS = () => (pronta ? Promise.resolve(RISPOSTA) : Promise.reject(new Error("chiusa")));

  card.hass = hassCon(callWS);
  await new Promise((r) => setImmediate(r));
  assert.match(card.shadowRoot.innerHTML, /Dati dell(&#39;|')anno non disponibili/);

  pronta = true;
  card.hass = hassCon(callWS);
  await new Promise((r) => setImmediate(r));
  assert.doesNotMatch(card.shadowRoot.innerHTML, /Dati dell(&#39;|')anno non disponibili/);
});

test("two cards in one page work with a shared hass object", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const Card = definiti.get("cvv-dashboard-card");
  const carte = [new Card(), new Card()];
  carte.forEach((c) => c.setConfig({}));
  const hass = hassCon(() => Promise.resolve(RISPOSTA));
  carte.forEach((c) => { c.hass = hass; });
  await new Promise((r) => setImmediate(r));
  for (const c of carte) assert.doesNotMatch(c.shadowRoot.innerHTML, /Dati dell(&#39;|')anno non disponibili/);
});

/** Contenitore minimo: tiene solo l'avviso di aggiornamento come primo figlio. */
function contenitoreFinto() {
  const c = { figli: [] };
  c.querySelector = (sel) => c.figli.find((f) => sel === `.${f.className}`) || null;
  c.prepend = (el) => { c.figli.unshift(el); el.remove = () => { c.figli = c.figli.filter((x) => x !== el); }; };
  return c;
}

function hassMarketplace({ admin, lista, stato = "on" }) {
  const voti = sensoreVoti();
  const chiamate = [];
  const hass = {
    user: { is_admin: admin },
    states: {
      [voti.entity_id]: voti,
      "update.cvv_dashboard_update": { entity_id: "update.cvv_dashboard_update", state: stato, attributes: { latest_version: "1.0" } },
    },
    entities: { "update.cvv_dashboard_update": { platform: "marketplace" } },
    callWS: (msg) => {
      chiamate.push(msg.type);
      return Promise.resolve(msg.type === "marketplace/repositories/list" ? lista : RISPOSTA);
    },
  };
  return { hass, chiamate };
}

function cardConAvviso(definiti) {
  const card = new (definiti.get("cvv-dashboard-card"))();
  const titolo = contenitoreFinto();
  card.shadowRoot.querySelector = (sel) => (sel === ".titolo" ? titolo : null);
  card.setConfig({});
  card.connectedCallback();
  return { card, titolo };
}

const LISTA = [
  { id: "111", full_name: "other/repo", pending_upgrade: true },
  { id: "222", full_name: "Sythos/Classeviva-Dashboard", pending_upgrade: true },
];

test("an administrator sees the alert when the Marketplace reports an update for this repository", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const { card, titolo } = cardConAvviso(definiti);
  const { hass, chiamate } = hassMarketplace({ admin: true, lista: LISTA });
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  assert.equal(titolo.figli.length, 1);
  assert.equal(titolo.figli[0].getAttribute("aria-label"), "Open Home Assistant updates");
  assert.ok(chiamate.includes("marketplace/repositories/list"));
  assert.ok(!chiamate.some((t) => t.startsWith("hacs/")));
});

test("selecting the alert opens the Home Assistant Updates page and does not call Home Assistant again", async () => {
  const { contesto, definiti, navigazioni, eventi } = nuovoContesto();
  carica(contesto);
  const { card, titolo } = cardConAvviso(definiti);
  const { hass, chiamate } = hassMarketplace({ admin: true, lista: LISTA });
  hass.callService = () => assert.fail("the card must not install an update");
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  const chiamateBase = chiamate.length;
  let fermato = false;
  let annullato = false;
  titolo.figli[0].ascoltatori.click({ stopPropagation: () => { fermato = true; }, preventDefault: () => { annullato = true; } });
  assert.deepEqual(navigazioni, ["/config/updates"]);
  assert.equal(eventi.length, 1);
  assert.equal(eventi[0].type, "location-changed");
  assert.ok(fermato && annullato);
  assert.equal(chiamate.length, chiamateBase);
});

test("the alert is hidden when the permission data is missing", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const { card, titolo } = cardConAvviso(definiti);
  const { hass, chiamate } = hassMarketplace({ admin: true, lista: LISTA });
  delete hass.user;
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  assert.equal(titolo.figli.length, 0);
  assert.ok(!chiamate.includes("marketplace/repositories/list"));
});

test("the alert is hidden for a user who is not an administrator", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const { card, titolo } = cardConAvviso(definiti);
  const { hass, chiamate } = hassMarketplace({ admin: false, lista: LISTA });
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  assert.equal(titolo.figli.length, 0);
  assert.ok(!chiamate.includes("marketplace/repositories/list"));
});

test("no available update for this repository shows no alert", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const { card, titolo } = cardConAvviso(definiti);
  const { hass } = hassMarketplace({ admin: true, lista: [{ ...LISTA[1], pending_upgrade: false }] });
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  assert.equal(titolo.figli.length, 0);
});

test("an update of a different repository does not show the alert", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const { card, titolo } = cardConAvviso(definiti);
  const { hass } = hassMarketplace({ admin: true, lista: [LISTA[0]] });
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  assert.equal(titolo.figli.length, 0);
});

test("a state update of a Marketplace entity changes the alert without a reload", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const { card, titolo } = cardConAvviso(definiti);
  const primo = hassMarketplace({ admin: true, lista: LISTA });
  card.hass = primo.hass;
  await new Promise((r) => setImmediate(r));
  assert.equal(titolo.figli.length, 1);

  const secondo = hassMarketplace({ admin: true, lista: [{ ...LISTA[1], pending_upgrade: false }], stato: "off" });
  card.hass = secondo.hass;
  await new Promise((r) => setImmediate(r));
  assert.equal(titolo.figli.length, 0);
  assert.equal(secondo.chiamate.filter((t) => t === "marketplace/repositories/list").length, 1);
});

test("a malformed Marketplace response shows no alert", async () => {
  for (const lista of [null, {}, "text", [null, 1, {}], [{ full_name: LISTA[1].full_name, pending_upgrade: true }]]) {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const { card, titolo } = cardConAvviso(definiti);
    card.hass = hassMarketplace({ admin: true, lista }).hass;
    await new Promise((r) => setImmediate(r));
    assert.equal(titolo.figli.length, 0, JSON.stringify(lista));
  }
});

test("a failing Marketplace command hides the alert and does not throw", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const { card, titolo } = cardConAvviso(definiti);
  const { hass } = hassMarketplace({ admin: true, lista: LISTA });
  const base = hass.callWS;
  hass.callWS = (msg) => (msg.type === "marketplace/repositories/list" ? Promise.reject({ code: "not_loaded" }) : base(msg));
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  assert.equal(titolo.figli.length, 0);
});

test("the recent grades are one row each, newest first, with date and subject", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const lunga = "Educazione civica, cittadinanza e costituzione";
  const items = [
    { data: "2026-10-20", materia: "storia", voto: "6", valore: 6, tipo: "Orale" },
    { data: "2026-10-26", materia: lunga, voto: "8+", valore: 8.25, tipo: "Scritto" },
  ];
  for (let i = 0; i < 15; i++) items.push({ data: "2026-09-01", materia: "Latino", voto: "7", valore: 7 });
  const html = card._vistaVoti({ voti: { attributes: { items } } });
  assert.equal((html.match(/class="voto-riga"/g) || []).length, 14);
  assert.ok(html.indexOf("26/10") < html.indexOf("20/10"));
  assert.match(html, new RegExp(`>8\\+<small>26/10</small></span><span class="voto-materia">${lunga}</span>`));
  assert.match(html, new RegExp(`title="${lunga} · Scritto"`));
  assert.match(html, /<span class="voto-materia">Storia<\/span>/);
  assert.match(CODICE, /\.voto-materia \{[^}]*text-overflow: ellipsis;[^}]*white-space: nowrap/);
  assert.match(CODICE, /\.voti \{ display: flex; flex-direction: column/);
});

test("the recent grades show the first-read date or no text", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const items = [
    { data: "2026-12-14", ricevuto_il: "2026-12-28", materia: "matematica", voto: "7½", valore: 7.5 },
    { data: "2026-12-10", ricevuto_il: "", materia: "storia", voto: "6", valore: 6 },
    { data: "2026-12-09", ricevuto_il: "non valida", materia: "latino", voto: "6", valore: 6 },
    { data: "2026-12-08", materia: "arte", voto: "6", valore: 6 },
  ];
  const html = card._vistaVoti({ voti: { attributes: { items } } });
  assert.match(html, /<small>14\/12<\/small><\/span><span class="voto-materia">Matematica \[Voto ricevuto il: 28\/12\/2026\]<\/span>/);
  assert.equal((html.match(/Voto ricevuto il/g) || []).length, 1);
  assert.doesNotMatch(html, /Registrazione precedente|\[\]/);
  assert.match(html, /<span class="voto-materia">Storia<\/span>/);
  assert.ok(html.indexOf("14/12") < html.indexOf("10/12"));
  assert.ok(html.indexOf("10/12") < html.indexOf("08/12"));
});

test("the maximum changes the scale of both grades views and not the colors", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const ent = {
    media: {
      state: "10",
      attributes: {
        per_periodo: { "Primo quadrimestre": 10 },
        per_materia: [{ materia: "storia", media: 10, voti: 1, insufficienze: 0 }],
      },
    },
  };
  for (const vista of ["_vistaMedie", "_vistaVoti"]) {
    card.setConfig({ massimo: 20 });
    const html = card[vista](ent);
    const [, giro] = html.match(/stroke-dasharray="([\d.]+)"/);
    const [, scarto] = html.match(/stroke-dashoffset="([\d.]+)"/);
    assert.equal(Number(scarto), Number(giro) / 2);
    assert.match(html, /--w:50%/);
    assert.ok(html.includes(`>${card._numero(10)}</span>`));
    card.setConfig({});
    const colori = (testo) => testo.match(/rgb\([\d,]+\)|#[0-9a-f]{6}/g);
    assert.deepEqual(colori(html), colori(card[vista](ent)));
  }
});

test("both grades views use one rule for a valid average", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const ent = (valore) => ({
    media: {
      state: valore,
      attributes: {
        per_periodo: { "Primo quadrimestre": valore },
        per_materia: [{ materia: "storia", media: valore, voti: 1, insufficienze: 0 }],
      },
    },
  });
  const testi = (html, classe) =>
    [...html.matchAll(new RegExp(`class="${classe}"[^>]*>([^<]*)<`, "g"))].map((m) => m[1].trim());
  const casi = [
    [0, "0.0"], ["0", "0.0"], ["0.0", "0.0"], [7.25, "7.25"], ["7.25", "7.25"],
    [null, null], [undefined, null], ["", null], ["   ", null], ["unknown", null],
    ["unavailable", null], ["7abc", null], [NaN, null], [Infinity, null], ["Infinity", null],
  ];
  for (const [valore, atteso] of casi) {
    const nome = String(valore);
    const testo = atteso ?? "—";
    const medie = card._vistaMedie(ent(valore));
    const voti = card._vistaVoti(ent(valore));
    assert.deepEqual(testi(medie, "num"), [testo], nome);
    assert.deepEqual(testi(medie, "val"), [testo], nome);
    assert.deepEqual(testi(voti, "val"), [testo], nome);
    assert.equal(voti.includes("Media generale"), atteso !== null, nome);
    assert.deepEqual(testi(voti, "num"), atteso === null ? [] : [atteso], nome);
    if (atteso === null) assert.match(medie, /--w:0%/, nome);
  }
});

test("a zero average without subject rows is not an empty view", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const vista = (state) => card._vistaMedie({ media: { state, attributes: {} } });
  assert.ok(!vista(0).includes("Nessuna media disponibile"));
  assert.ok(vista(null).includes("Nessuna media disponibile"));
});

test("the noticeboard actions carry the entry and the year of the displayed notices", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const vista = (chiave) => card._vistaBacheca({
    bacheca: {
      attributes: {
        entry_id: chiave,
        testi_da_caricare: 1,
        items: [{ pub_id: "1", titolo: "T", attiva: true, letto: false, testo: "" }],
      },
    },
  });
  for (const chiave of ["entry_b", "entry_b:2025"]) {
    const html = vista(chiave);
    assert.match(html, new RegExp(`data-azione="testi" data-entry="${chiave}"`));
    assert.match(html, new RegExp(`data-azione="aggiorna" data-entry="${chiave}"`));
  }
  // the click handler splits the internal key: the service gets the entry and the year apart
  const inizio = CODICE.indexOf("function bersaglioAzione");
  const fine = CODICE.indexOf("function annoEtichetta");
  const bersaglio = vm.runInNewContext(`${CODICE.slice(inizio, fine)}\nbersaglioAzione`);
  assert.deepEqual({ ...bersaglio("entry_b") }, { entry_id: "entry_b" });
  assert.deepEqual({ ...bersaglio("entry_b:2025") }, { entry_id: "entry_b", anno: 2025 });
  assert.deepEqual({ ...bersaglio("") }, {});
});

function vistaBacheca(attributes, state = "0") {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  return card._vistaBacheca({ bacheca: { state, attributes: { entry_id: "entry_a", ...attributes } } });
}

test("the text action follows the count of the integration, also with a shown text", () => {
  const items = [{ pub_id: "1", titolo: "T", attiva: true, letto: false, testo: "salvato" }];
  assert.match(vistaBacheca({ items, testi_da_caricare: 1 }), /Carica 1 testi/);
  assert.doesNotMatch(vistaBacheca({ items, testi_da_caricare: 0 }), /data-azione="testi"/);
});

test("an empty text that the integration cannot load gives no text action", () => {
  const items = [{ pub_id: "1", titolo: "T", attiva: true, letto: false, testo: "" }];
  assert.doesNotMatch(vistaBacheca({ items, testi_da_caricare: 0 }), /data-azione="testi"/);
});

test("a valid empty noticeboard answer shows the empty state", () => {
  const html = vistaBacheca({ items: [], stato_dati: "ok" });
  assert.match(html, /Nessuna comunicazione\./);
  assert.match(html, /data-azione="aggiorna" data-entry="entry_a"/);
  assert.doesNotMatch(html, /non disponibili|Aggiornamento non riuscito/);
});

test("a failed first noticeboard read does not show an empty state", () => {
  const html = vistaBacheca({ items: [], stato_dati: "errore" });
  assert.match(html, /Comunicazioni non disponibili\./);
  assert.doesNotMatch(html, /Nessuna comunicazione/);
  assert.match(html, /data-azione="aggiorna" data-entry="entry_a"/);
});

test("an unavailable noticeboard sensor shows no empty state and no action", () => {
  const html = vistaBacheca({ entry_id: undefined }, "unavailable");
  assert.match(html, /Comunicazioni non disponibili\./);
  assert.doesNotMatch(html, /Nessuna comunicazione|data-azione/);
});

test("an old noticeboard list is marked until a later valid answer", () => {
  const items = [{ pub_id: "1", titolo: "T", letto: true, testo: "x" }];
  const vecchio = vistaBacheca({ items, stato_dati: "errore" });
  assert.match(vecchio, /Aggiornamento non riuscito/);
  assert.match(vecchio, /data-azione="aggiorna" data-entry="entry_a"/);
  assert.match(vecchio, /class="com /);
  assert.doesNotMatch(vistaBacheca({ items, stato_dati: "ok" }), /Aggiornamento non riuscito|non disponibili/);
});

test("an unread notice has a read action with and without its text", () => {
  for (const [testo, etichetta] of [["", "Apri \\(la segna come letta\\)"], ["x", "Segna come letta"]]) {
    const html = vistaBacheca({ items: [{ pub_id: "7", titolo: "T", letto: false, testo }] });
    assert.match(html, new RegExp(`data-entry="entry_a" data-leggi="7">${etichetta}</button>`));
  }
});

test("a read notice has no read action", () => {
  for (const testo of ["", "x"]) {
    const html = vistaBacheca({ items: [{ pub_id: "7", titolo: "T", letto: true, testo }] });
    assert.doesNotMatch(html, /data-leggi/);
  }
});

test("a notice with an unknown read status is not unread and can still be opened", () => {
  const html = vistaBacheca({ items: [{ pub_id: "7", titolo: "T", letto: null, testo: "x" }] });
  assert.doesNotMatch(html, /tag nuovo|com nuova|Solo da leggere \(/);
  assert.match(html, /data-entry="entry_a" data-leggi="7"/);
});

/** A notice box with loaded text, its expand button and its read button. */
function riquadroConTesto() {
  const rimossi = [];
  const elemento = (nome) => ({ remove: () => rimossi.push(nome) });
  const anteprima = { replaceWith(nuovo) { this.nuovo = nuovo; } };
  const parti = {
    ".testo": anteprima,
    "[data-espandi]": elemento("espandi"),
    ".tag.nuovo": elemento("tag"),
  };
  const box = {
    classList: { remove: (classe) => rimossi.push(classe) },
    querySelector: (s) => parti[s] || null,
  };
  return { box, anteprima, rimossi };
}

test("the read action replaces the loaded text of a notice", async () => {
  const { box, anteprima, rimossi } = riquadroConTesto();
  await clicApri({ anno: 2026, box });
  assert.equal(anteprima.nuovo.textContent, "testo");
  assert.deepEqual(rimossi, ["nuova", "tag", "espandi", "leggi"]);
});

test("a failed read action keeps a notice with loaded text unread", async () => {
  const { box, anteprima, rimossi } = riquadroConTesto();
  const { pulsante } = await clicApri({
    anno: 2026, box, servizio: () => Promise.reject(new Error("uncertain")),
  });
  assert.deepEqual(rimossi, []);
  assert.equal(anteprima.nuovo, undefined);
  assert.equal(pulsante.textContent, "Errore.");
  assert.equal(pulsante.disabled, false);
});

test("the expand button of a notice calls no service", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ vista: "bacheca" });
  const pulsante = {
    dataset: { espandi: "7" },
    closest: () => ({ querySelector: () => ({ dataset: { corto: "a…", lungo: "abc" } }) }),
    addEventListener(tipo, funzione) { this.clic = funzione; },
  };
  card.shadowRoot.querySelectorAll = (s) => (s === "[data-espandi]" ? [pulsante] : []);
  const servizi = [];
  const hass = hassCon(() => Promise.resolve(RISPOSTA));
  hass.callService = (...dati) => servizi.push(dati);
  card.hass = hass;
  return new Promise((r) => setImmediate(r)).then(() => {
    pulsante.clic();
    assert.equal(pulsante.textContent, "Riduci");
    assert.deepEqual(servizi, []);
  });
});

/** Clicks one noticeboard button on the given year. Gives the calls that follow the click. */
async function clicBacheca({ anno, azione = "aggiorna", servizio = () => Promise.resolve() }) {
  const { contesto, definiti } = nuovoContesto();
  contesto.localStorage.getItem = () => String(anno);
  contesto.setTimeout = () => 0;
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const pulsante = {
    dataset: { azione, entry: anno === 2026 ? "entry_a" : `entry_a:${anno}` },
    textContent: "",
    addEventListener(tipo, funzione) { this.clic = funzione; },
  };
  card.shadowRoot.querySelectorAll = (s) => (s === "[data-azione]" ? [pulsante] : []);
  const richieste = [];
  const servizi = [];
  const hass = hassCon((msg) => {
    richieste.push({ ...msg });
    return Promise.resolve({ ...RISPOSTA, anno: msg.anno || 2026, anni: [2026, 2025, 2024] });
  });
  hass.callService = (dominio, nome, dati) => {
    servizi.push({ nome, dati: { ...dati } });
    return servizio(card);
  };
  card.setConfig({ vista: "bacheca" });
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  // a saved year without a sensor first reads the list of years
  const prima = richieste.length;
  assert.equal(prima, anno === 2026 ? 1 : 2);
  await pulsante.clic();
  await new Promise((r) => setImmediate(r));
  return { servizi, richieste: richieste.slice(prima), pulsante };
}

test("a noticeboard action on an on-demand year loads the data of that year again", async () => {
  for (const [azione, nome] of [["testi", "carica_testi_bacheca"], ["aggiorna", "aggiorna"]]) {
    const { servizi, richieste } = await clicBacheca({ anno: 2025, azione });
    assert.deepEqual(servizi, [{ nome, dati: { entry_id: "entry_a", anno: 2025 } }]);
    assert.deepEqual(richieste, [{
      type: "cvv_dashboard/card_data", entity_id: "sensor.cvv_dashboard_mario_voti", anno: 2025,
    }]);
  }
});

test("loading notice texts does not report a false full success", async () => {
  for (const [response, etichetta, messaggio] of [
    [{ completate: 1 }, "Fatto.", null],
    [{ completate: 1, scartate: 2 }, "Parziale.", "Caricamento dei testi parziale"],
    [{ completate: 0, errori: 1 }, "Errore.", "Caricamento dei testi non riuscito"],
  ]) {
    let scheda;
    const { pulsante } = await clicBacheca({
      anno: 2026, azione: "testi",
      servizio: (card) => {
        scheda = card;
        return Promise.resolve({ response });
      },
    });
    assert.equal(pulsante.textContent, etichetta);
    if (!messaggio) assert.equal(scheda._esitoTesti, null);
    else {
      assert.equal(scheda._esitoTesti.entry, "entry_a");
      assert.ok(scheda._esitoTesti.messaggio.startsWith(messaggio));
    }
  }
});

test("the noticeboard shows the status of a partial load of the texts", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ vista: "bacheca" });
  const ent = { bacheca: { state: "1", attributes: {
    entry_id: "entry_a", items: [{ pub_id: "7", titolo: "T", testo: "", attiva: true }],
  } } };
  card._esitoTesti = { entry: "entry_a", messaggio: "Caricamento dei testi parziale." };
  assert.match(card._vistaBacheca(ent), /role="status">Caricamento dei testi parziale\./);
  card._esitoTesti = { entry: "entry_b", messaggio: "Caricamento dei testi parziale." };
  assert.doesNotMatch(card._vistaBacheca(ent), /parziale/);
});

test("a noticeboard action on a configured year sends no extra data request", async () => {
  const { servizi, richieste } = await clicBacheca({ anno: 2026 });
  assert.deepEqual(servizi, [{ nome: "aggiorna", dati: { entry_id: "entry_a" } }]);
  assert.deepEqual(richieste, []);
});

test("a failed noticeboard action sends no extra data request", async () => {
  const { richieste, pulsante } = await clicBacheca({
    anno: 2025, servizio: () => Promise.reject(new Error("refused")),
  });
  assert.deepEqual(richieste, []);
  assert.equal(pulsante.textContent, "Errore.");
});

test("a noticeboard action does not load its year again after a change of the year", async () => {
  const { richieste } = await clicBacheca({
    anno: 2025,
    servizio: async (card) => {
      // the user selects another year while the service runs
      card._annoUtente = 2024;
      card.hass = card._hass;
    },
  });
  assert.deepEqual(richieste.map((m) => m.anno), [2024]);
});

/**
 * Clicks the button that opens notice "7". The button has the data of the drawn card.
 * Gives the calls that follow the click.
 */
async function clicApri({ anno, servizio, box = null, config = {}, entry = "entry_a" }) {
  const { contesto, definiti } = nuovoContesto();
  contesto.localStorage.getItem = () => String(anno);
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const pulsante = {
    dataset: {},
    textContent: "",
    closest: () => box,
    remove: () => box.classList.remove("leggi"),
    addEventListener(tipo, funzione) { this.clic = funzione; },
  };
  card.shadowRoot.querySelectorAll = (s) => (s === "[data-leggi]" ? [pulsante] : []);
  const richieste = [];
  const servizi = [];
  const hass = hassCon((msg) => {
    richieste.push({ ...msg });
    const mostrato = msg.anno || 2026;
    const bacheca = {
      state: "1",
      attributes: {
        entry_id: mostrato === 2026 ? entry : `${entry}:${mostrato}`,
        anno_inizio: mostrato,
        items: [{ pub_id: "7", titolo: "T", attiva: true, letto: false, testo: "" }],
      },
    };
    return Promise.resolve({ ...RISPOSTA, anno: mostrato, anni: [2026, 2025], entita: { bacheca } });
  });
  hass.states["sensor.cvv_dashboard_luigi_voti"] = {
    ...sensoreVoti(), entity_id: "sensor.cvv_dashboard_luigi_voti",
  };
  hass.callService = (dominio, nome, dati) => {
    servizi.push({ nome, dati: { ...dati } });
    return servizio ? servizio() : Promise.resolve({ response: { testo: "testo" } });
  };
  card.setConfig({ vista: "bacheca", ...config });
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  const disegnato = card.shadowRoot.innerHTML.match(
    /data-entry="([^"]*)" data-leggi="([^"]*)" data-anno="([^"]*)"/
  );
  assert.ok(disegnato, "the card draws the read button with its year");
  [, pulsante.dataset.entry, pulsante.dataset.leggi, pulsante.dataset.anno] = disegnato;
  const prima = richieste.length;
  await pulsante.clic();
  await new Promise((r) => setImmediate(r));
  return { servizi, richieste: richieste.slice(prima), pulsante };
}

test("opening a notice of a configured year sends the entry and the displayed year", async () => {
  const { servizi, richieste } = await clicApri({ anno: 2026 });
  assert.deepEqual(servizi, [{
    nome: "leggi_comunicazione", dati: { pub_id: "7", entry_id: "entry_a", anno: 2026 },
  }]);
  assert.deepEqual(richieste, []);
});

test("opening a notice on the card of another entry sends that entry and the year", async () => {
  const { servizi } = await clicApri({
    anno: 2026, entry: "entry_b", config: { voti: "sensor.cvv_dashboard_luigi_voti" },
  });
  assert.deepEqual(servizi, [{
    nome: "leggi_comunicazione", dati: { pub_id: "7", entry_id: "entry_b", anno: 2026 },
  }]);
});

test("a notice from a sensor without a school year has no year on its button", () => {
  const html = vistaBacheca({ items: [{ pub_id: "7", titolo: "T", letto: false, testo: "x" }] });
  assert.doesNotMatch(html, /data-anno/);
});

test("opening a notice of an on-demand year sends the entry and the year apart", async () => {
  const { servizi, richieste } = await clicApri({ anno: 2025 });
  assert.deepEqual(servizi, [{
    nome: "leggi_comunicazione", dati: { pub_id: "7", entry_id: "entry_a", anno: 2025 },
  }]);
  assert.deepEqual(richieste, [{
    type: "cvv_dashboard/card_data", entity_id: "sensor.cvv_dashboard_mario_voti", anno: 2025,
  }]);
});

test("a notice that does not open sends no extra data request", async () => {
  const { richieste, pulsante } = await clicApri({
    anno: 2025, servizio: () => Promise.reject(new Error("refused")),
  });
  assert.deepEqual(richieste, []);
  assert.equal(pulsante.textContent, "Errore.");
});

function cardAnni(config, salvato = null) {
  const { contesto, definiti } = nuovoContesto();
  contesto.localStorage.getItem = () => salvato;
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card._hass = hassCon(() => Promise.resolve(RISPOSTA));
  card.setConfig(config);
  card._anniServer = [2026, 2025];
  return card;
}

function annoDelMenu(card) {
  const html = card._htmlSelettore();
  const voce = /<option value="(\w+)" selected>/.exec(html);
  return { html, valore: voce && voce[1] };
}

test("Automatic uses the year that its label shows", () => {
  const card = cardAnni({});
  const elenco = card._elencoAnni();
  const automatico = card._annoAutomatico(elenco);
  assert.equal(card._annoRichiesto(elenco), automatico);
  const { html, valore } = annoDelMenu(card);
  assert.equal(valore, "auto");
  assert.match(html, new RegExp(`Automatico \\(${automatico % 100}/`));
});

test("a manual choice of the same year gives the same year as Automatic", () => {
  const card = cardAnni({});
  const elenco = card._elencoAnni();
  const automatico = card._annoAutomatico(elenco);
  card._annoUtente = automatico;
  assert.equal(card._annoRichiesto(elenco), automatico);
});

test("a manual choice of a past year is kept", () => {
  const card = cardAnni({}, "2025");
  assert.equal(card._annoUtente, 2025);
  assert.equal(card._annoRichiesto(card._elencoAnni()), 2025);
  assert.equal(annoDelMenu(card).valore, "2025");
});

test("with a fixed year and no choice the menu shows the fixed year, not Automatic", () => {
  const card = cardAnni({ anno_scolastico: "25/26" });
  assert.equal(card._annoRichiesto(card._elencoAnni()), 2025);
  assert.equal(annoDelMenu(card).valore, "2025");
});

test("with a fixed year the choice Automatic uses the automatic year", () => {
  const card = cardAnni({ anno_scolastico: "25/26" }, "auto");
  const elenco = card._elencoAnni();
  assert.equal(card._annoUtente, "auto");
  assert.equal(card._annoRichiesto(elenco), card._annoAutomatico(elenco));
  assert.equal(annoDelMenu(card).valore, "auto");
});

test("the card shows the year of the data when the menu shows another year", () => {
  const dati = (anno) => ({ voti: { attributes: { anno, items: [] } } });
  const card = cardAnni({});
  card._disegna(dati("25/26"));
  assert.match(card.shadowRoot.innerHTML, /<span class="anno">25\/26<\/span>/);
  card._disegna(dati("26/27"));
  assert.doesNotMatch(card.shadowRoot.innerHTML, /<span class="anno">/);
});

test("a saved choice wins over the fixed year", () => {
  const card = cardAnni({ anno_scolastico: "25/26" }, "2026");
  assert.equal(card._annoRichiesto(card._elencoAnni()), 2026);
  assert.equal(annoDelMenu(card).valore, "2026");
});

test("one year in use needs no year menu", () => {
  const card = cardAnni({});
  card._anniServer = [];
  assert.equal(card._htmlSelettore(), "");
});

test("one year with a different fixed year keeps the year menu", () => {
  const card = cardAnni({ anno_scolastico: "20/21" });
  card._anniServer = [];
  const { html, valore } = annoDelMenu(card);
  assert.equal(valore, "2020");
  assert.deepEqual([...html.matchAll(/<option value="(\w+)"/g)].map((x) => x[1]), ["auto", "2026", "2020"]);
});

test("without any school year there is no year menu", () => {
  const card = cardAnni({});
  card._anniServer = [];
  delete card._hass.states["sensor.cvv_dashboard_mario_voti"].attributes.anno;
  assert.equal(card._selezionaAnno(), null);
  assert.equal(card._htmlSelettore(), "");
});

function cardAvvio(config, salvato, callWS) {
  const { contesto, definiti } = nuovoContesto();
  contesto.localStorage.getItem = () => salvato;
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const hass = hassCon(callWS);
  card.setConfig(config);
  return { card, hass };
}

test("a configured year with a local sensor loads from that sensor", () => {
  const { card, hass } = cardAvvio({ anno_scolastico: "26/27" }, null, () => Promise.resolve(RISPOSTA));
  card._hass = hass;
  const scelto = card._selezionaAnno();
  assert.equal(scelto.anno, 2026);
  assert.equal(scelto.remoto, false);
  assert.ok(!scelto.nonDisponibile);
});

for (const selettore of [true, false]) {
  test(`a configured year without a sensor is requested at cold start (selector ${selettore})`, () => {
    const chiamate = [];
    const { card, hass } = cardAvvio({ anno_scolastico: "25/26", selettore_anno: selettore }, null, (msg) => {
      chiamate.push(msg);
      return Promise.resolve({ ...RISPOSTA, anno: 2025, anni: [2026, 2025] });
    });
    assert.equal(card._anniServer.length, 0);
    card.hass = hass;
    assert.equal(chiamate.length, 1);
    assert.equal(chiamate[0].type, "cvv_dashboard/card_data");
    assert.equal(chiamate[0].anno, 2025);
    assert.equal(chiamate[0].entity_id, "sensor.cvv_dashboard_mario_voti");
  });
}

test("a saved choice wins over the configured year at cold start", async () => {
  const chiamate = [];
  const { card, hass } = cardAvvio({ anno_scolastico: "24/25" }, "2025", (msg) => {
    chiamate.push(msg);
    return Promise.resolve({ ...RISPOSTA, anno: msg.anno || 2026, anni: [2026, 2025] });
  });
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  assert.deepEqual(chiamate.map((m) => m.anno), [undefined, 2025]);
});

/** Panel with a browser storage. Anna has three years on the register, Giovanna has one. */
function pannelloConAnni(salvati) {
  const { contesto, definiti } = nuovoContesto();
  const memoria = new Map(Object.entries(salvati));
  contesto.localStorage = {
    getItem: (k) => (memoria.has(k) ? memoria.get(k) : null),
    setItem: (k, v) => memoria.set(k, String(v)),
    removeItem: (k) => memoria.delete(k),
  };
  carica(contesto);
  const anni = { anna: [2026, 2025, 2024], giovanna: [2026] };
  const richieste = [];
  const pannello = nuovoPannello(definiti, ["anna", "giovanna"]);
  pannello._hass.callWS = (msg) => {
    const studente = msg.entity_id.includes("giovanna") ? "giovanna" : "anna";
    richieste.push({ studente, anno: msg.anno });
    if (msg.anno !== undefined && !anni[studente].includes(msg.anno)) {
      return Promise.reject(Object.assign(new Error("no year"), { code: "anno_non_disponibile" }));
    }
    return Promise.resolve({ nome: studente, anno: msg.anno || 2026, anni: anni[studente], entita: {} });
  };
  const apri = async (studente) => {
    richieste.length = 0;
    pannello._scegli(studente);
    await new Promise((r) => setImmediate(r));
    return richieste.map((r) => `${r.studente}:${r.anno}`);
  };
  return { pannello, memoria, apri };
}

const CHIAVE_ANNO_PANNELLO = "cvv-dashboard-card:anno:pannello:";

test("the panel keeps a separate year for each student", async () => {
  const { pannello, memoria, apri } = pannelloConAnni({ [`${CHIAVE_ANNO_PANNELLO}anna`]: "2024" });
  assert.deepEqual(await apri("anna"), ["anna:undefined", "anna:2024"]);
  assert.deepEqual(await apri("giovanna"), ["giovanna:2026"]);
  assert.equal(pannello._card._annoUtente, null);
  assert.deepEqual(await apri("anna"), ["anna:undefined", "anna:2024"]);
  assert.equal(memoria.has(`${CHIAVE_ANNO_PANNELLO}giovanna`), false);
});

test("an unavailable saved year of a student with one year falls back to Automatic", async () => {
  const { pannello, apri } = pannelloConAnni({ [`${CHIAVE_ANNO_PANNELLO}giovanna`]: "2024" });
  assert.deepEqual(await apri("giovanna"), ["giovanna:undefined", "giovanna:2026"]);
  assert.equal(pannello._card._annoUtente, "auto");
  assert.doesNotMatch(pannello._card.shadowRoot.innerHTML, /no year/);
});

test("the old year of the whole panel applies to no student", async () => {
  const { apri } = pannelloConAnni({ "cvv-dashboard-card:anno:pannello": "2024" });
  assert.deepEqual(await apri("giovanna"), ["giovanna:2026"]);
});

test("cards with different grades sensors do not share the saved year", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ voti: "sensor.cvv_dashboard_anna_voti" });
  const prima = card._chiaveAnno();
  card.setConfig({ voti: "sensor.cvv_dashboard_giovanna_voti" });
  assert.notEqual(card._chiaveAnno(), prima);
});

test("a year of the list is requested for the account that gave the list", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const richieste = [];
  const stati = {};
  for (const [studente, anno] of [["anna", "26/27"], ["giovanna", "25/26"]]) {
    const id = `sensor.cvv_dashboard_${studente}_voti`;
    stati[id] = { entity_id: id, state: "7", last_updated: "2026-10-01T10:00:00Z", attributes: { anno } };
  }
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ anno_scolastico: "25/26" });
  card.hass = {
    states: stati,
    callWS: (msg) => {
      richieste.push(msg);
      return Promise.resolve({ ...RISPOSTA, anno: msg.anno, anni: [2026, 2025, 2023] });
    },
  };
  await new Promise((r) => setImmediate(r));
  assert.equal(richieste[0].entity_id, "sensor.cvv_dashboard_giovanna_voti");
  assert.equal(card._sensoreVoti().entity_id, "sensor.cvv_dashboard_giovanna_voti");
});

/** Card with one sensor of 25/26. The server also lists 26/27. Records requests and drawings. */
async function cardNuovoAnno(config, salvato = null) {
  const chiamate = [];
  const { card, hass } = cardAvvio(config, salvato, (msg) => {
    chiamate.push(msg.anno);
    return Promise.resolve({
      ...RISPOSTA, anno: msg.anno, anni: [2026, 2025],
      entita: { media: { state: "7", attributes: {} } },
    });
  });
  hass.states["sensor.cvv_dashboard_mario_voti"].attributes.anno = "25/26";
  const disegni = [];
  const disegna = card._disegna.bind(card);
  card._disegna = (ent) => {
    disegni.push(ent.media.attributes.anno);
    disegna(ent);
  };
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  // a later state update of an unrelated entity
  card.hass = { ...hass, states: { ...hass.states, "sun.sun": { last_updated: "x" } } };
  await new Promise((r) => setImmediate(r));
  return { card, chiamate, disegni };
}

test("Automatic requests the newer year of the list before the first drawing", async () => {
  const { card, chiamate, disegni } = await cardNuovoAnno({});
  const anno = card._annoAutomatico(card._elencoAnni());
  const etichetta = `${anno % 100}/${(anno % 100) + 1}`;
  assert.deepEqual(chiamate, [2025, 2026]);
  assert.deepEqual(disegni, [etichetta]);
  assert.match(card.shadowRoot.innerHTML,
    new RegExp(`<option value="auto" selected>Automatico \\(${etichetta}\\)`));
  assert.doesNotMatch(card.shadowRoot.innerHTML, /<span class="anno">/);
});

for (const [titolo, config, salvato] of [
  ["a manual year", {}, "2025"],
  ["a fixed year", { anno_scolastico: "25/26" }, null],
  ["a disabled selector", { selettore_anno: false }, null],
  ["a disabled selector with a fixed year", { selettore_anno: false, anno_scolastico: "25/26" }, null],
]) {
  test(`${titolo} stays after the card gets a newer year`, async () => {
    const { chiamate, disegni } = await cardNuovoAnno(config, salvato);
    assert.deepEqual(chiamate, [2025]);
    assert.deepEqual(disegni, ["25/26"]);
  });
}

test("a rejected configured year keeps the menu with Automatic when there is one local year", async () => {
  const errore = Object.assign(new Error("no year"), { code: "anno_non_disponibile" });
  const { card, hass } = cardAvvio({ anno_scolastico: "25/26" }, null, () => Promise.reject(errore));
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  assert.match(card.shadowRoot.innerHTML, /<option value="auto" >Automatico/);
  assert.match(card.shadowRoot.innerHTML, /<option value="2026" >/);
});

for (const [titolo, attributo, anno] of [
  ["a previous year with a local sensor", "25/26", 2025],
  ["the current year with a local sensor", "26/27", 2026],
]) {
  test(`the data request names ${titolo}`, () => {
    const chiamate = [];
    const { card, hass } = cardAvvio({}, String(anno), (msg) => {
      chiamate.push(msg);
      return Promise.resolve({ ...RISPOSTA, anno, anni: [2026, 2025] });
    });
    hass.states["sensor.cvv_dashboard_mario_voti"].attributes.anno = attributo;
    card.hass = hass;
    assert.equal(chiamate.length, 1);
    assert.equal(chiamate[0].type, "cvv_dashboard/card_data");
    assert.equal(chiamate[0].anno, anno);
  });
}

test("the card shows the server message when the configured year is rejected", async () => {
  const errore = Object.assign(new Error("Anno 2025 non disponibile per questo account."), {
    code: "anno_non_disponibile",
  });
  const { card, hass } = cardAvvio({ anno_scolastico: "25/26", selettore_anno: false }, null,
    () => Promise.reject(errore));
  card.hass = hass;
  await new Promise((risolvi) => setTimeout(risolvi, 0));
  assert.match(card.shadowRoot.innerHTML, /Anno 2025 non disponibile per questo account\./);
});

test("the Agenda view shows a clear error when the portal data failed", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const errore = card._vistaAgenda({ agenda: { attributes: { items: [], stato_dati: "errore" } } });
  assert.match(errore, /Agenda non disponibile/);
  const vuoto = card._vistaAgenda({ agenda: { attributes: { items: [], stato_dati: "ok" } } });
  assert.match(vuoto, /Nessun evento in agenda/);
});

function statiStudenti(ordine) {
  const stati = {};
  for (const studente of ordine) {
    for (const etichetta of ["voti", "media", "bacheca", "agenda", "note", "scrutini", "colloqui", "assenze_e_ritardi"]) {
      const id = `sensor.cvv_dashboard_${studente}_${etichetta}`;
      stati[id] = {
        entity_id: id,
        state: studente,
        last_updated: "2026-10-01T10:00:00Z",
        attributes: { anno: "26/27", studente },
      };
    }
  }
  return stati;
}

const TIPI_CARD = {
  media: "media", voti: "voti", bacheca: "bacheca", agenda: "agenda", note: "note",
  scrutini: "scrutini", colloqui: "colloqui", assenze: "assenze_e_ritardi",
};

/** Sensors of one student. The sensor whose type does not agree with the name is first, or last. */
function statiNomeAmbiguo(studente, sbagliatoPrima) {
  const sbagliato = { votini: "media", median: "voti", note: "media" }[studente];
  const tipi = Object.values(TIPI_CARD).filter((t) => t !== sbagliato);
  if (sbagliatoPrima) tipi.unshift(sbagliato);
  else tipi.push(sbagliato);
  return Object.fromEntries(tipi.map((tipo) => {
    const id = `sensor.cvv_dashboard_${studente}_${tipo}`;
    return [id, { entity_id: id, state: "7", last_updated: "2026-10-01T10:00:00Z", attributes: { anno: "26/27" } }];
  }));
}

for (const studente of ["votini", "median", "note"]) {
  for (const sbagliatoPrima of [true, false]) {
    const ordine = sbagliatoPrima ? "first" : "last";
    test(`the name ${studente} does not change the sensor type (wrong type ${ordine})`, async () => {
      const { contesto, definiti } = nuovoContesto();
      carica(contesto);
      const stati = statiNomeAmbiguo(studente, sbagliatoPrima);
      const voti = `sensor.cvv_dashboard_${studente}_voti`;
      for (const config of [{}, { account: studente }]) {
        const richieste = [];
        const card = new (definiti.get("cvv-dashboard-card"))();
        card.setConfig(config);
        card.hass = {
          states: stati,
          callWS: (msg) => { richieste.push(msg); return Promise.resolve(RISPOSTA); },
        };
        await new Promise((r) => setImmediate(r));
        assert.equal(richieste[0].entity_id, voti);
        assert.equal(card._sensoreVoti().entity_id, voti);
        const trovate = card._entita();
        for (const [chiave, tipo] of Object.entries(TIPI_CARD)) {
          assert.equal(trovate[chiave].entity_id, `sensor.cvv_dashboard_${studente}_${tipo}`);
        }
      }
    });
  }
}

test("a sensor of a different type does not add a school year", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const stati = statiNomeAmbiguo("votini", true);
  stati["sensor.cvv_dashboard_votini_media"].attributes.anno = "24/25";
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ account: "votini" });
  card._hass = { states: stati };
  assert.deepEqual([...card._elencoAnni().map((x) => x.anno)], [2026]);
});

test("explicit sensor IDs and IDs with a number suffix still work", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const stati = {};
  for (const id of ["sensor.registro_voti_di_casa", "sensor.cvv_dashboard_mario_media_2"]) {
    stati[id] = { entity_id: id, state: "7", attributes: {} };
  }
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ voti: "sensor.registro_voti_di_casa" });
  card._hass = { states: stati };
  assert.equal(card._entita().voti.entity_id, "sensor.registro_voti_di_casa");
  assert.equal(card._entita().media.entity_id, "sensor.cvv_dashboard_mario_media_2");
});

for (const ordine of [["giovanna", "anna"], ["anna", "giovanna"]]) {
  test(`an account matches only its own sensors (order ${ordine.join(", ")})`, () => {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    for (const studente of ["anna", "giovanna"]) {
      const card = new (definiti.get("cvv-dashboard-card"))();
      card._hass = { states: statiStudenti(ordine), callWS: () => Promise.resolve(RISPOSTA) };
      card.setConfig({ account: studente });
      const entita = card._entita();
      for (const chiave of ["media", "voti", "bacheca", "agenda", "note", "scrutini", "colloqui", "assenze"]) {
        assert.ok(entita[chiave], `${studente} ${chiave}`);
        assert.equal(entita[chiave].attributes.studente, studente, `${studente} ${chiave}`);
      }
      const selezione = card._selezionaAnno();
      assert.equal(selezione.entity.attributes.studente, studente);
      assert.equal(selezione.remoto, false);
    }
  });

  test(`a remote year uses a sensor of the same account (order ${ordine.join(", ")})`, () => {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const card = new (definiti.get("cvv-dashboard-card"))();
    card._hass = { states: statiStudenti(ordine), callWS: () => Promise.resolve(RISPOSTA) };
    card.setConfig({ account: "anna" });
    card._anniServer = [2026, 2025];
    card._annoUtente = 2025;
    const selezione = card._selezionaAnno();
    assert.equal(selezione.remoto, true);
    assert.equal(selezione.entity.attributes.studente, "anna");
  });

  test(`the panel lists the exact students (order ${ordine.join(", ")})`, () => {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const pannello = new (definiti.get("cvv-dashboard-card-panel"))();
    pannello._hass = { states: statiStudenti(ordine) };
    pannello._panel = { config: {} };
    assert.deepEqual([...pannello._elencaStudenti()], ["anna", "giovanna"]);
    pannello._panel = { config: { studenti: ["anna"] } };
    assert.deepEqual([...pannello._elencaStudenti()], ["anna"]);
  });
}

// Two synthetic accounts with the same first name. Home Assistant adds _2 to the entity IDs
// of the second account. With different configured years the IDs differ only by the year.
function hassOmonimi(anni) {
  const states = {};
  const entities = {};
  const devices = {};
  for (const [conto, elenco] of Object.entries(anni)) {
    for (const anno of elenco) {
      const dispositivo = `disp_${conto}_${anno || "auto"}`;
      const etichetta = anno ? `${anno % 100}/${(anno + 1) % 100}` : "";
      devices[dispositivo] = {
        identifiers: [["cvv_dashboard", anno ? `${conto}_${anno}` : conto]],
        name: `CVV Dashboard Luca${etichetta ? ` ${etichetta}` : ""}`,
      };
      for (const tipo of Object.values(TIPI_CARD)) {
        const base = `sensor.cvv_dashboard_luca${etichetta ? `_${etichetta.replace("/", "_")}` : ""}_${tipo}`;
        const id = states[base] ? `${base}_2` : base;
        states[id] = {
          entity_id: id, state: "7", last_updated: "2026-10-01T10:00:00Z",
          attributes: { anno: etichetta || "26/27", conto },
        };
        entities[id] = { device_id: dispositivo };
      }
    }
  }
  return { states, entities, devices, callWS: () => Promise.resolve(RISPOSTA) };
}

/** Checks that all sensors and actions of a card belong to one account. */
function verificaConto(card, conto) {
  for (const [chiave, ent] of Object.entries(card._entita())) {
    assert.ok(ent, `${conto} ${chiave}`);
    assert.equal(ent.attributes.conto, conto, `${conto} ${chiave}`);
  }
  assert.equal(card._selezionaAnno().entity.attributes.conto, conto);
  assert.equal(card._sensoreVoti().attributes.conto, conto);
}

for (const [caso, anni] of [
  ["one school year", { 111: [null], 222: [null] }],
  ["different configured years", { 111: [null], 222: [2025] }],
  ["two configured years", { 111: [2026], 222: [2025] }],
]) {
  test(`the panel keeps two accounts with the same name apart (${caso})`, () => {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const pannello = nuovoPannello(definiti, []);
    pannello._hass = hassOmonimi(anni);
    const elenco = [...pannello._elencaStudenti()];
    assert.equal(elenco.length, 2);
    assert.equal(new Set(elenco.map((v) => pannello._etichetta(v))).size, 2);
    const visti = [];
    for (const valore of [...elenco, elenco[0]]) {
      pannello._scegli(valore);
      pannello._aggiorna();
      const conto = pannello._card._entita().voti.attributes.conto;
      verificaConto(pannello._card, conto);
      visti.push(conto);
    }
    assert.deepEqual(visti.slice(0, 2).sort(), ["111", "222"]);
    assert.equal(visti[2], visti[0]);
  });
}

test("the panel keeps equal student numbers of two portal servers apart", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const pannello = nuovoPannello(definiti, []);
  pannello._hass = hassOmonimi({ 111: [2025], "111_sm": [2025] });
  // the integration puts the school year before the server marker
  for (const dispositivo of Object.values(pannello._hass.devices)) {
    const identificativo = dispositivo.identifiers[0];
    identificativo[1] = identificativo[1].replace(/^(111)_sm_(\d{4})$/, "$1_$2_sm");
  }
  const elenco = [...pannello._elencaStudenti()];
  assert.equal(elenco.length, 2);
  const visti = elenco.map((valore) => {
    pannello._scegli(valore);
    pannello._aggiorna();
    const conto = pannello._card._entita().voti.attributes.conto;
    verificaConto(pannello._card, conto);
    return conto;
  });
  assert.deepEqual(visti.sort(), ["111", "111_sm"]);
});

test("the fallback does not join two accounts with the same name", async () => {
  // one school year in both accounts, and different entity IDs without a "_2" suffix
  const hass = hassOmonimi({ 111: [null], 222: [2026] });
  for (const stati of [hass.states, Object.fromEntries(Object.entries(hass.states).reverse())]) {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const card = new (definiti.get("cvv-dashboard-card"))();
    card.setConfig({ account: "disp_111_auto" });
    card.hass = { ...hass, states: stati, callWS: () => Promise.reject({ code: "unknown_command" }) };
    await new Promise((r) => setImmediate(r));
    const conti = Object.values(card._datiEntita).filter(Boolean).map((e) => e.attributes.conto);
    assert.ok(conti.length);
    assert.deepEqual([...new Set(conti)], ["111"]);
  }
});

test("the account option accepts a device ID and each account keeps its own years", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const hass = hassOmonimi({ 111: [null, 2025], 222: [2024] });
  const chiavi = [];
  for (const [dispositivo, conto, anni] of [
    ["disp_111_auto", "111", [2026, 2025]],
    ["disp_222_2024", "222", [2024]],
  ]) {
    const card = new (definiti.get("cvv-dashboard-card"))();
    card._hass = hass;
    card.setConfig({ account: dispositivo, chiave_anno: "pannello" });
    assert.deepEqual([...card._elencoAnni().map((x) => x.anno)], anni);
    assert.equal(card._selezionaAnno().entity.attributes.conto, conto);
    chiavi.push(card._chiaveAnno());
  }
  assert.notEqual(chiavi[0], chiavi[1]);
});

test("the panel configuration selects the second account with the same name", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const pannello = new (definiti.get("cvv-dashboard-card-panel"))();
  pannello._hass = hassOmonimi({ 111: [null], 222: [null] });
  pannello._panel = { config: { studenti: [{ account: "disp_222_auto", nome: "Second" }, "luca"] } };
  assert.deepEqual([...pannello._elencaStudenti()], ["222", "luca"]);
  assert.equal(pannello._etichetta("222"), "Second");
});

test("the school years of one account stay one student in the panel", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const pannello = new (definiti.get("cvv-dashboard-card-panel"))();
  pannello._hass = hassOmonimi({ 111: [null, 2025] });
  pannello._panel = { config: {} };
  assert.deepEqual([...pannello._elencaStudenti()], ["luca"]);
});

test("an account that is only a part of another name has no sensors", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card._hass = { states: statiStudenti(["giovanna"]), callWS: () => Promise.resolve(RISPOSTA) };
  card.setConfig({ account: "anna" });
  assert.equal(card._entita().voti, undefined);
  assert.equal(card._selezionaAnno(), null);
});

const TITOLI = { anna: "Anna", giovanna: "Giovanna" };

function nuovoPannello(definiti, ordine) {
  const pannello = new (definiti.get("cvv-dashboard-card-panel"))();
  const contenuto = { innerHTML: "", replaceChildren() {} };
  pannello.shadowRoot.querySelector = (selettore) => (selettore === ".contenuto" ? contenuto : null);
  pannello._disegnaStudenti = () => {};
  pannello._segnaAttivo = () => {};
  pannello._card = new (definiti.get("cvv-dashboard-card"))();
  pannello._card.isConnected = true;
  pannello._hass = { states: statiStudenti(ordine), callWS: () => Promise.resolve(RISPOSTA) };
  pannello._panel = { config: {} };
  return pannello;
}

function verificaPannello(pannello, studente) {
  assert.equal(pannello._chiaveCard, studente);
  const card = pannello._card;
  assert.equal(card._config.account, studente);
  assert.equal(card._config.titolo, TITOLI[studente]);
  for (const [chiave, ent] of Object.entries(card._entita())) {
    assert.ok(ent, `${studente} ${chiave}`);
    assert.equal(ent.attributes.studente, studente, `${studente} ${chiave}`);
  }
  assert.equal(card._selezionaAnno().entity.attributes.studente, studente);
}

for (const ordine of [["giovanna", "anna"], ["anna", "giovanna"]]) {
  test(`each panel shows only the data of the selected student (order ${ordine.join(", ")})`, () => {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    for (const studente of ["anna", "giovanna"]) {
      const pannello = nuovoPannello(definiti, ordine);
      pannello._scelto = studente;
      pannello._aggiorna();
      verificaPannello(pannello, studente);
    }
  });

  test(`a panel changes the data when the user selects another student (order ${ordine.join(", ")})`, () => {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const pannello = nuovoPannello(definiti, ordine);
    pannello._scelto = "anna";
    pannello._aggiorna();
    verificaPannello(pannello, "anna");
    pannello._scegli("giovanna");
    verificaPannello(pannello, "giovanna");
    pannello._scegli("anna");
    verificaPannello(pannello, "anna");
  });
}

test("an explicit sensor keeps the complete WebSocket list and gives the entity ID", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const sensore = sensoreVoti();
  sensore.attributes.items = [{ id: 0 }];
  const completi = Array.from({ length: 150 }, (_, i) => ({ id: i }));
  const risposta = {
    nome: "Mario", anno: 2026, anni: [2026],
    entita: { voti: { state: 150, attributes: { anno: "26/27", items: completi } } },
  };
  card.setConfig({ voti: sensore.entity_id });
  card.hass = { states: { [sensore.entity_id]: sensore }, callWS: () => Promise.resolve(risposta) };
  await new Promise((r) => setImmediate(r));
  const voti = card._datiEntita.voti;
  assert.equal(voti.attributes.items.length, 150);
  assert.equal(voti.entity_id, sensore.entity_id);
});

for (const [caso, idNote, entities] of [
  ["by its ID", "sensor.cvv_dashboard_anna_note", undefined],
  ["by its device", "sensor.note_rinominate", {
    "sensor.cvv_dashboard_mario_voti": { device_id: "mario" },
    "sensor.note_rinominate": { device_id: "anna" },
  }],
]) {
  test(`an explicit sensor of another student (${caso}) keeps its own data and entity ID`, async () => {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const card = new (definiti.get("cvv-dashboard-card"))();
    const voti = sensoreVoti();
    const note = { ...sensoreVoti(), entity_id: idNote, attributes: { anno: "26/27", items: [{ id: "anna" }] } };
    const risposta = {
      nome: "Mario", anno: 2026, anni: [2026],
      entita: { note: { state: 1, attributes: { anno: "26/27", items: [{ id: "mario" }] } } },
    };
    card.setConfig({ voti: voti.entity_id, note: note.entity_id });
    card.hass = {
      states: { [voti.entity_id]: voti, [note.entity_id]: note },
      entities,
      callWS: () => Promise.resolve(risposta),
    };
    await new Promise((r) => setImmediate(r));
    assert.equal(card._datiEntita.note.entity_id, idNote);
    assert.equal(card._datiEntita.note.attributes.items[0].id, "anna");
  });
}

test("an explicit sensor of another year does not change the displayed data", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const voti = sensoreVoti();
  const note = {
    ...sensoreVoti(), entity_id: "sensor.cvv_dashboard_mario_25_26_note",
    attributes: { anno: "25/26", items: [{ id: "old" }] },
  };
  const risposta = {
    nome: "Mario", anno: 2026, anni: [2026],
    entita: { note: { state: 1, attributes: { anno: "26/27", items: [{ id: "new" }] } } },
  };
  card.setConfig({ voti: voti.entity_id, note: note.entity_id });
  card.hass = {
    states: { [voti.entity_id]: voti, [note.entity_id]: note },
    callWS: () => Promise.resolve(risposta),
  };
  await new Promise((r) => setImmediate(r));
  assert.equal(card._datiEntita.note.entity_id, undefined);
  assert.equal(card._datiEntita.note.attributes.items[0].id, "new");
});

test("automatic selection shows the complete WebSocket list", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const items = Array.from({ length: 150 }, (_, i) => ({ id: i }));
  card.setConfig({});
  card.hass = hassCon(() => Promise.resolve({
    ...RISPOSTA, entita: { voti: { state: 150, attributes: { anno: "26/27", items } } },
  }));
  await new Promise((r) => setImmediate(r));
  assert.equal(card._datiEntita.voti.attributes.items.length, 150);
});

test("an explicit sensor gives the data when the WebSocket command is not available", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const sensore = sensoreVoti();
  sensore.attributes.items = [{ id: 0 }];
  card.setConfig({ voti: sensore.entity_id });
  card.hass = {
    states: { [sensore.entity_id]: sensore },
    callWS: () => Promise.reject({ code: "unknown_command" }),
  };
  await new Promise((r) => setImmediate(r));
  assert.equal(card._datiEntita.voti, sensore);
});

const TIPI_RIPIEGO = {
  media: "media", voti: "voti", bacheca: "bacheca", agenda: "agenda", note: "note",
  scrutini: "scrutini", colloqui: "colloqui", assenze: "assenze_e_ritardi",
};

/** Sensors of two years. Bacheca and Colloqui have no year attribute, as in the integration. */
function statiDueAnni(studente = "mario") {
  const stati = {};
  for (const [suffisso, anno] of [["", "26/27"], ["_25_26", "25/26"]]) {
    for (const tipo of Object.values(TIPI_RIPIEGO)) {
      const id = `sensor.cvv_dashboard_${studente}${suffisso}_${tipo}`;
      const senzaAnno = tipo === "bacheca" || tipo === "colloqui";
      stati[id] = {
        entity_id: id, state: "0", last_updated: "2026-10-01T10:00:00Z",
        attributes: senzaAnno ? {} : { anno },
      };
    }
  }
  return stati;
}

const invertiti = (stati) => Object.fromEntries(Object.entries(stati).reverse());

async function ripiego({ config = {}, salvato = null, stati }) {
  const { contesto, definiti } = nuovoContesto();
  contesto.localStorage.getItem = () => salvato;
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig(config);
  const callWS = () => Promise.reject({ code: "unknown_command" });
  card.hass = { states: stati, callWS };
  await new Promise((r) => setImmediate(r));
  return { card, callWS };
}

function idRipiego(card) {
  return Object.fromEntries(Object.keys(TIPI_RIPIEGO)
    .map((chiave) => [chiave, (card._datiEntita[chiave] || {}).entity_id]));
}

function idAttesi(suffisso, studente = "mario") {
  return Object.fromEntries(Object.entries(TIPI_RIPIEGO).map(([chiave, tipo]) => [
    chiave,
    tipo === "bacheca" || tipo === "colloqui"
      ? undefined : `sensor.cvv_dashboard_${studente}${suffisso}_${tipo}`,
  ]));
}

test("the fallback uses the saved year, in each order of the sensors", async () => {
  for (const stati of [statiDueAnni(), invertiti(statiDueAnni())]) {
    const { card } = await ripiego({ salvato: "2025", stati });
    assert.deepEqual(idRipiego(card), idAttesi("_25_26"));
  }
});

test("the fallback uses the year that the user selects in the menu", async () => {
  for (const stati of [statiDueAnni(), invertiti(statiDueAnni())]) {
    const { card, callWS } = await ripiego({ stati });
    assert.deepEqual(idRipiego(card), idAttesi(""));
    card._annoUtente = 2025;
    card.hass = { states: stati, callWS };
    await new Promise((r) => setImmediate(r));
    assert.deepEqual(idRipiego(card), idAttesi("_25_26"));
  }
});

test("the fallback shows no sensor for a selected year without a sensor", async () => {
  const { card } = await ripiego({ salvato: "2023", stati: statiDueAnni() });
  assert.deepEqual(Object.values(idRipiego(card)).filter(Boolean), []);
});

test("the fallback leaves a section empty when its year is not certain", async () => {
  const stati = statiDueAnni();
  delete stati["sensor.cvv_dashboard_mario_25_26_note"];
  stati["sensor.cvv_dashboard_mario_25_26_media"].state = "unavailable";
  stati["sensor.cvv_dashboard_mario_25_26_media"].attributes = {};
  const { card } = await ripiego({
    config: { scrutini: "sensor.cvv_dashboard_mario_scrutini" }, salvato: "2025", stati,
  });
  const trovati = idRipiego(card);
  assert.equal(trovati.note, undefined);
  assert.equal(trovati.media, undefined);
  assert.equal(trovati.scrutini, undefined);
  assert.equal(trovati.voti, "sensor.cvv_dashboard_mario_25_26_voti");
});

test("the fallback does not join two accounts", async () => {
  const tutti = { ...statiDueAnni("anna"), ...statiDueAnni() };
  for (const stati of [tutti, invertiti(tutti)]) {
    const { card } = await ripiego({ config: { account: "mario" }, salvato: "2025", stati });
    assert.deepEqual(idRipiego(card), idAttesi("_25_26"));
    const senzaAccount = await ripiego({ salvato: "2025", stati });
    assert.deepEqual(Object.values(idRipiego(senzaAccount.card)).filter(Boolean), []);
  }
});

/** DOMParser minimo per i testi di prova: tag ben formati, attributi tra virgolette. */
class ParserDiProva {
  parseFromString(sorgente) {
    const decodifica = (s) => s.replace(/&(amp|lt|gt|quot|#39);/g,
      (_, n) => ({ amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'" }[n]));
    const elemento = (tag, attributi = {}) => ({
      nodeType: 1,
      tagName: tag.toUpperCase(),
      childNodes: [],
      getAttribute: (n) => (n in attributi ? attributi[n] : null),
      get textContent() { return this.childNodes.map((n) => n.textContent).join(""); },
    });
    const body = elemento("body");
    const pila = [body];
    const pezzi = sorgente.matchAll(/<(\/?)([a-z][a-z0-9]*)([^>]*)>|[^<]+/gi);
    for (const [pezzo, chiusura, tag, resto] of pezzi) {
      if (!tag) {
        const testo = decodifica(pezzo);
        pila.at(-1).childNodes.push({ nodeType: 3, nodeValue: testo, textContent: testo });
      } else if (chiusura) {
        pila.pop();
      } else {
        const attributi = Object.fromEntries(
          [...resto.matchAll(/([a-z-]+)="([^"]*)"/gi)].map((m) => [m[1], decodifica(m[2])]));
        const nodo = elemento(tag, attributi);
        pila.at(-1).childNodes.push(nodo);
        if (tag.toLowerCase() !== "br") pila.push(nodo);
      }
    }
    const querySelectorAll = (selettore) => {
      const nomi = selettore.split(",").map((s) => s.trim().toUpperCase());
      const trovati = [];
      const cerca = (padre) => (padre.childNodes || []).forEach((n) => {
        if (nomi.includes(n.tagName))
          trovati.push({ remove: () => { padre.childNodes = padre.childNodes.filter((x) => x !== n); } });
        cerca(n);
      });
      cerca(body);
      return trovati;
    };
    return { body, querySelectorAll };
  }
}

/** Disegna una comunicazione; ritorna la vista, il testo iniziale e l'HTML ricostruito. */
function comunicazione(testo, { troncato = false } = {}) {
  const { contesto, definiti } = nuovoContesto();
  Object.assign(contesto, { DOMParser: ParserDiProva, Node: { ELEMENT_NODE: 1, TEXT_NODE: 3 }, URL });
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const items = [{ pub_id: "1", titolo: "T", letto: true, testo, troncato }];
  const html = card._vistaBacheca({ bacheca: { attributes: { items } } });
  const [, visibile] = /<div class="testo"[^>]*>([\s\S]*?)<\/div>/.exec(html);
  return { html, visibile, ricco: card._comunicazioneHtml(testo) };
}

test("a short notice keeps its safe link active without an expansion button", () => {
  const { html, visibile } = comunicazione('<p><a href="https://example.org/a">Avviso</a></p>');
  assert.equal(visibile,
    '<a href="https://example.org/a" target="_blank" rel="noopener noreferrer">Avviso</a>');
  assert.doesNotMatch(html, /data-espandi/);
});

test("a long or truncated notice shows a text preview and keeps the link for the expansion", () => {
  const link = '<a href="https://example.org/a">Avviso</a>';
  for (const [testo, opzioni] of [
    [`<p>${"parola ".repeat(40)}${link}</p>`, {}],
    [`<p>${link}</p>`, { troncato: true }],
  ]) {
    const { html, visibile, ricco } = comunicazione(testo, opzioni);
    assert.doesNotMatch(visibile, /<a /);
    assert.match(visibile, /…$/);
    assert.match(html, /data-espandi="1"/);
    assert.match(html, /data-html="[^"]*&lt;a href=/);
    assert.match(ricco.html,
      /<a href="https:\/\/example\.org\/a" target="_blank" rel="noopener noreferrer">Avviso<\/a>/);
  }
});

test("a short notice blocks unsupported schemes, scripts and event attributes", () => {
  const { visibile } = comunicazione(
    '<p onclick="x()"><script>x()</script><a href="javascript:x()">uno</a>' +
    '<a href="data:text/html,x">due</a><a href="mailto:a@example.org">tre</a>' +
    '<a href="https://example.org/" onmouseover="x()">quattro</a></p>');
  assert.equal(visibile,
    'tre<a href="https://example.org/" target="_blank" rel="noopener noreferrer">quattro</a>');
});

for (const [vista, chiave, soloCompiti] of [["Agenda", "agenda", false], ["homework", "compiti", true]]) {
  test(`the ${vista} view marks saved rows after a failed read and clears the mark later`, () => {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const card = new (definiti.get("cvv-dashboard-card"))();
    card.setConfig({});
    const items = [{ inizio: "2999-01-01", materia: "Materia", note: "saved row", tipo: "Compiti" }];
    const disegna = (stato_dati) =>
      card._vistaAgenda({ [chiave]: { attributes: { items, stato_dati } } }, soloCompiti);
    assert.match(disegna("conservato"), /potrebbero non essere aggiornati[\s\S]*saved row/);
    assert.match(disegna("errore"), /possono essere incompleti[\s\S]*saved row/);
    assert.doesNotMatch(disegna("ok"), /Aggiornamento non riuscito|Lettura non completa/);
  });
}

// The dates of the Agenda depend on the school year. The homework dates do not.
function righeDellAnno(annoScolastico, soloCompiti) {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const riga = (inizio, note) => ({ inizio, note, materia: "Materia", tipo: "Compiti" });
  const items = [riga("2000-10-01", "earlier row"), riga("2999-01-01", "later row")];
  const anno = `${annoScolastico}/${annoScolastico + 1}`;
  return card._vistaAgenda(
    { media: { attributes: { anno } }, agenda: { attributes: { items } } },
    soloCompiti,
  );
}

const adessoPerAnno = new Date();
const annoInCorso = adessoPerAnno.getFullYear() - (adessoPerAnno.getMonth() >= 8 ? 0 : 1);

test("the Agenda of the active school year hides earlier dates", () => {
  const html = righeDellAnno(annoInCorso, false);
  assert.match(html, /later row/);
  assert.doesNotMatch(html, /earlier row/);
});

test("the Agenda of a completed school year shows all dates", () => {
  assert.match(righeDellAnno(2000, false), /earlier row[\s\S]*later row/);
});

test("the homework view hides earlier dates for each school year", () => {
  for (const anno of [2000, annoInCorso]) {
    const html = righeDellAnno(anno, true);
    assert.match(html, /later row/);
    assert.doesNotMatch(html, /earlier row/);
  }
});

test("the Agenda groups and shows the local day and time of the integration", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const riga = (inizio, note) => ({ inizio, note, materia: "Materia", tipo: "Verifica" });
  const items = [
    riga("2999-10-08T01:30:00+02:00", "after midnight"),
    riga("2999-10-07T23:00:00+02:00", "before midnight"),
    riga("2999-10-08T00:30:00+02:00", "first of the day"),
  ];
  const html = card._vistaAgenda({ agenda: { attributes: { items } } });
  assert.equal(html.match(/class="giorno"/g).length, 2);
  assert.match(html,
    /7 ottobre[\s\S]*23:00[\s\S]*before midnight[\s\S]*8 ottobre[\s\S]*00:30[\s\S]*first of the day[\s\S]*01:30[\s\S]*after midnight/);
});

// The two zones are 26 hours apart: their dates are always different.
for (const fuso of ["Pacific/Kiritimati", "Etc/GMT+12"]) {
  test(`today is the date in the Home Assistant time zone ${fuso}`, () => {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const card = new (definiti.get("cvv-dashboard-card"))();
    card.setConfig({});
    card._hass = { config: { time_zone: fuso } };
    const giorno = (scarto) => new Intl.DateTimeFormat("sv-SE", { timeZone: fuso })
      .format(new Date(Date.now() + scarto * 86400000));
    const items = [
      { inizio: giorno(-1), note: "yesterday row", tipo: "Compiti" },
      { inizio: giorno(0), note: "today row", tipo: "Compiti" },
    ];
    const ent = { agenda: { attributes: { items } }, compiti: { attributes: { items } } };
    for (const soloCompiti of [false, true]) {
      const html = card._vistaAgenda(ent, soloCompiti);
      assert.match(html, /today row/);
      assert.doesNotMatch(html, /yesterday row/);
    }
  });
}

test("an unavailable Agenda sensor never gives a confirmed empty list", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const ent = { agenda: { state: "unavailable", attributes: {} } };
  assert.match(card._vistaAgenda(ent), /Agenda non disponibile/);
  assert.match(card._vistaAgenda(ent, true), /Compiti non disponibili/);
});

test("a change of the Agenda sensor state redraws the card", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const id = "sensor.cvv_dashboard_mario_agenda";
  const stato = (last_updated) => ({ states: { [id]: { entity_id: id, last_updated, attributes: {} } } });
  let disegni = 0;
  card._disegna = () => { disegni += 1; };
  card.hass = stato("2026-10-01T10:00:00Z");
  card.hass = stato("2026-10-01T10:00:00Z");
  card.hass = stato("2026-10-01T11:00:00Z");
  assert.equal(disegni, 2);
});

test("a new Agenda revision makes the card request the full Agenda again", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const id = "sensor.cvv_dashboard_mario_agenda";
  const voti = sensoreVoti();
  let richieste = 0;
  const callWS = () => {
    richieste += 1;
    return Promise.resolve(RISPOSTA);
  };
  // Home Assistant changes last_updated when an attribute such as agenda_revisione changes.
  const stato = (agenda_revisione, last_updated) => ({
    states: {
      [voti.entity_id]: voti,
      [id]: { entity_id: id, state: "60", last_updated, attributes: { agenda_revisione } },
    },
    callWS,
  });
  for (const hass of [
    stato("a", "2026-10-01T10:00:00Z"),
    stato("a", "2026-10-01T10:00:00Z"),
    stato("b", "2026-10-01T11:00:00Z"),
  ]) {
    card.hass = hass;
    await new Promise((r) => setImmediate(r));
  }
  assert.equal(richieste, 2);
});

for (const sezione of ["voti", "bacheca", "note", "scrutini", "colloqui", "assenze"]) {
  const attributo = `${sezione}_revisione`;
  test(`a new ${attributo} value makes the card request the full data again`, async () => {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const card = new (definiti.get("cvv-dashboard-card"))();
    card.setConfig({});
    const voti = sensoreVoti();
    const id = sezione === "voti" ? voti.entity_id : `sensor.cvv_dashboard_mario_${sezione}`;
    let richieste = 0;
    const callWS = () => {
      richieste += 1;
      return Promise.resolve(RISPOSTA);
    };
    const stato = (revisione, last_updated) => ({
      states: {
        [voti.entity_id]: voti,
        [id]: {
          ...voti, entity_id: id, last_updated,
          attributes: { ...voti.attributes, [attributo]: revisione },
        },
      },
      callWS,
    });
    for (const hass of [
      stato("a", "2026-10-01T10:00:00Z"),
      stato("a", "2026-10-01T10:00:00Z"),
      stato("b", "2026-10-01T11:00:00Z"),
    ]) {
      card.hass = hass;
      await new Promise((r) => setImmediate(r));
    }
    assert.equal(richieste, 2);
  });
}

/** Card of a year on demand, with fake timers. */
async function cardConTimer(risposte) {
  const { contesto, definiti } = nuovoContesto();
  const timer = new Map();
  let id = 0;
  contesto.setTimeout = (funzione, ms) => { timer.set(++id, { funzione, ms }); return id; };
  contesto.clearTimeout = (n) => timer.delete(n);
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  let richieste = 0;
  card.setConfig({ anno_scolastico: "25/26" });
  card.hass = hassCon(() => Promise.resolve({
    nome: "Mario", anno: 2025, anni: [2026, 2025], entita: {},
    aggiornamento: risposte[richieste++],
  }));
  await new Promise((r) => setImmediate(r));
  return { card, timer, richieste: () => richieste };
}

const FALLITO = { stato: "errore", ultimo: "2026-12-22T09:05:00+01:00", riprova_tra: 300 };

test("a failed refresh shows a warning and the card asks again after the pause", async () => {
  const { card, timer, richieste } = await cardConTimer([FALLITO, { stato: "ok", riprova_tra: 0 }]);
  assert.match(card.shadowRoot.innerHTML, /non sono aggiornati\. Ultimo aggiornamento riuscito: 22\/12\/2026 alle 09:05/);
  assert.equal(timer.size, 1);
  const [{ funzione, ms }] = timer.values();
  assert.ok(ms > 300000 && ms <= 301000);
  timer.clear();
  funzione();
  // the saved data and the warning stay until the answer
  assert.doesNotMatch(card.shadowRoot.innerHTML, /Caricamento anno/);
  assert.match(card.shadowRoot.innerHTML, /non sono aggiornati/);
  await new Promise((r) => setImmediate(r));
  assert.equal(richieste(), 2);
  assert.doesNotMatch(card.shadowRoot.innerHTML, /non sono aggiornati/);
  assert.equal(timer.size, 0);
});

test("a card that leaves the page stops the retry and starts it again on return", async () => {
  const { card, timer } = await cardConTimer([FALLITO]);
  card.disconnectedCallback();
  assert.equal(timer.size, 0);
  card.connectedCallback();
  assert.equal(timer.size, 1);
});

/** Card of a year on demand with a fake clock. Each answer is a status or an error. */
async function cardConCache(risposte) {
  const { contesto, definiti } = nuovoContesto();
  const timer = new Map();
  let id = 0;
  let ora = 1_000_000;
  contesto.Date = class extends Date { static now() { return ora; } };
  contesto.setTimeout = (funzione, ms) => { timer.set(++id, { funzione, alle: ora + ms }); return id; };
  contesto.clearTimeout = (n) => timer.delete(n);
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const richieste = [];
  const hass = hassCon((msg) => {
    const risposta = risposte[Math.min(richieste.push(msg), risposte.length) - 1];
    return risposta instanceof Error ? Promise.reject(risposta) : Promise.resolve({
      nome: "Mario", anno: msg.anno, anni: [2026, 2025, 2024], entita: {}, aggiornamento: risposta,
    });
  });
  const attendi = () => new Promise((r) => setImmediate(r));
  const avanza = async (secondi) => {
    ora += secondi * 1000;
    for (const [n, t] of [...timer]) {
      if (t.alle <= ora) { timer.delete(n); t.funzione(); }
    }
    await attendi();
  };
  card.setConfig({ anno_scolastico: "25/26" });
  card.hass = hass;
  await attendi();
  return { card, hass, timer, richieste, avanza, attendi };
}

const FRESCO = { stato: "ok", ultimo: "2026-12-22T09:05:00+01:00", riprova_tra: 0, scade_tra: 1800 };
const NON_ATTUALI = /non sono aggiornati\. Ultimo aggiornamento riuscito: 22\/12\/2026 alle 09:05/;

test("a year on demand is requested again when its cache expires", async () => {
  const { card, hass, timer, richieste, avanza } = await cardConCache([FRESCO]);
  card.hass = { ...hass };
  assert.equal(timer.size, 1);
  await avanza(1800);
  assert.equal(richieste.length, 1);
  await avanza(1);
  assert.equal(richieste.length, 2);
  assert.equal(richieste[1].anno, 2025);
  assert.doesNotMatch(card.shadowRoot.innerHTML, /Caricamento anno|non sono aggiornati/);
  assert.equal(timer.size, 1);
});

test("a cache near its expiry is requested again after the remaining time", async () => {
  for (const resto of [5, 0]) {
    const { richieste, avanza } = await cardConCache([{ ...FRESCO, scade_tra: resto }, FRESCO]);
    await avanza(resto);
    assert.equal(richieste.length, 1);
    await avanza(1);
    assert.equal(richieste.length, 2);
  }
});

test("a failed request at cache expiry keeps the data and uses the pause", async () => {
  const temporaneo = Object.assign(new Error("Riprova."), {
    code: "anno_errore_temporaneo",
    translation_placeholders: { riprova_tra: "120" },
  });
  const rete = new Error("connection lost");
  for (const [errore, pausa] of [[temporaneo, 120], [rete, 300]]) {
    const { card, hass, timer, richieste, avanza } =
      await cardConCache([FRESCO, errore, errore, FRESCO]);
    await avanza(1801);
    assert.match(card.shadowRoot.innerHTML, NON_ATTUALI);
    assert.doesNotMatch(card.shadowRoot.innerHTML, /Caricamento anno|Dati dell'anno non disponibili/);
    card.hass = { ...hass };
    await avanza(pausa);
    assert.equal(richieste.length, 2);
    assert.equal(timer.size, 1);
    await avanza(1);
    assert.equal(richieste.length, 3);
    assert.match(card.shadowRoot.innerHTML, NON_ATTUALI);
    await avanza(pausa + 1);
    assert.equal(richieste.length, 4);
    assert.doesNotMatch(card.shadowRoot.innerHTML, /non sono aggiornati/);
  }
});

test("a change of year or account replaces the cache timer", async () => {
  const anno = await cardConCache([FRESCO, { ...FRESCO, scade_tra: 3000 }]);
  anno.card._annoUtente = 2024;
  anno.card._impronta = null;
  anno.card.hass = { ...anno.hass };
  await anno.attendi();
  assert.equal(anno.timer.size, 1);
  await anno.avanza(1801);
  assert.equal(anno.richieste.length, 2);
  await anno.avanza(1200);
  assert.equal(anno.richieste[2].anno, 2024);

  const account = await cardConCache([FRESCO, { stato: "ok", riprova_tra: 0 }]);
  account.card.setConfig({ anno_scolastico: "25/26", account: "mario" });
  await account.attendi();
  assert.equal(account.richieste.length, 2);
  assert.equal(account.timer.size, 0);
});

test("a card that returns to the page requests an expired cache again", async () => {
  const { card, timer, richieste, avanza } = await cardConCache([FRESCO]);
  card.disconnectedCallback();
  assert.equal(timer.size, 0);
  await avanza(4000);
  assert.equal(richieste.length, 1);
  card.connectedCallback();
  assert.equal(timer.size, 1);
  await avanza(0);
  assert.equal(richieste.length, 2);
});

/** Fixed-year card without a local sensor of that year. The first request fails. */
async function cardConErrore(errore) {
  const { contesto, definiti } = nuovoContesto();
  const timer = new Map();
  let id = 0;
  contesto.setTimeout = (funzione, ms) => { timer.set(++id, { funzione, ms }); return id; };
  contesto.clearTimeout = (n) => timer.delete(n);
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  let richieste = 0;
  const hass = hassCon(() => {
    richieste += 1;
    return richieste === 1
      ? Promise.reject(errore)
      : Promise.resolve({ nome: "Mario", anno: 2025, anni: [2026, 2025], entita: {} });
  });
  card.setConfig({ anno_scolastico: "25/26" });
  card.hass = hass;
  await new Promise((r) => setImmediate(r));
  return { card, hass, timer, richieste: () => richieste };
}

test("a temporary year failure is requested again after the pause", async () => {
  const errore = Object.assign(new Error("Riprova tra qualche minuto."), {
    code: "anno_errore_temporaneo",
    translation_placeholders: { riprova_tra: "120" },
  });
  const { card, hass, timer, richieste } = await cardConErrore(errore);
  assert.match(card.shadowRoot.innerHTML, /Riprova tra qualche minuto\./);
  // a render without a change of the sensors does not ask again
  card.hass = { ...hass };
  assert.equal(richieste(), 1);
  assert.equal(timer.size, 1);
  const [{ funzione, ms }] = timer.values();
  assert.ok(ms > 120000 && ms <= 121000);
  timer.clear();
  funzione();
  await new Promise((r) => setImmediate(r));
  assert.equal(richieste(), 2);
  assert.doesNotMatch(card.shadowRoot.innerHTML, /Riprova tra qualche minuto/);
  assert.equal(timer.size, 0);
});

test("an unsupported year is not requested again", async () => {
  const errore = Object.assign(new Error("no year"), { code: "anno_non_disponibile" });
  const { card, hass, timer, richieste } = await cardConErrore(errore);
  card.hass = { ...hass };
  card.disconnectedCallback();
  card.connectedCallback();
  assert.equal(timer.size, 0);
  assert.equal(richieste(), 1);
});

/** Editor with stub controls. It records each event that the editor sends. */
function editorAnni(config, anni = ["26/27"]) {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const editor = new (definiti.get("cvv-dashboard-card-editor"))();
  const controlli = {};
  editor.shadowRoot.querySelector = (nome) => {
    const controllo = { addEventListener: (tipo, funzione) => { controllo[tipo] = funzione; } };
    controlli[nome] = controllo;
    return controllo;
  };
  const eventi = [];
  editor.dispatchEvent = (evento) => eventi.push(evento);
  const hass = (elenco) => ({
    states: Object.fromEntries(elenco.map((anno, i) => [
      `sensor.cvv_dashboard_mario_${i}_voti`, { attributes: { anno } },
    ])),
  });
  editor.setConfig(config);
  editor.hass = hass(anni);
  // A browser shows the first option when no option has the "selected" mark.
  const mostrato = () => {
    const html = editor.shadowRoot.innerHTML;
    const voce = /<option value="(\d*)" selected>([^<]*)</.exec(html) ||
      /<option value="(\d*)"[^>]*>([^<]*)</.exec(html);
    return { valore: voce[1], testo: voce[2] };
  };
  const scegli = (valore) => controlli["#anno"].change({ target: { value: valore } });
  return { editor, eventi, mostrato, scegli, aggiorna: (elenco) => { editor.hass = hass(elenco); } };
}

test("the editor shows a configured year that no sensor has", () => {
  const { editor, mostrato } = editorAnni({ anno_scolastico: "25/26" });
  assert.deepEqual(mostrato(), { valore: "2025", testo: "25/26 · configurato, non confermato" });
  assert.match(editor.shadowRoot.innerHTML, /<option value="2026" >26\/27<\/option>/);
  assert.match(editor.shadowRoot.innerHTML, /<option value="">Automatico/);
});

test("the editor shows the configured year when there is no year sensor", () => {
  const { mostrato } = editorAnni({ anno_scolastico: "25/26" }, []);
  assert.equal(mostrato().valore, "2025");
});

test("the editor removes the mark when a sensor confirms the configured year", () => {
  const { editor, eventi, mostrato, aggiorna } = editorAnni({ anno_scolastico: "25/26" });
  aggiorna(["26/27", "25/26"]);
  assert.deepEqual(mostrato(), { valore: "2025", testo: "25/26" });
  assert.equal(editor.shadowRoot.innerHTML.match(/<option value="2025"/g).length, 1);
  assert.doesNotMatch(editor.shadowRoot.innerHTML, /non confermato/);
  assert.equal(eventi.length, 0);
});

test("the editor does not change the configuration when it opens", () => {
  const config = { anno_scolastico: "25/26", selettore_anno: false };
  const { editor, eventi, aggiorna } = editorAnni(config);
  aggiorna(["26/27"]);
  assert.equal(eventi.length, 0);
  assert.deepEqual({ ...editor._config }, config);
});

test("the editor can select Automatic for a configured year without a sensor", () => {
  const { eventi, mostrato, scegli } = editorAnni({ anno_scolastico: "25/26" });
  // Automatic is not the shown value, so its selection sends a change event.
  assert.notEqual(mostrato().valore, "");
  scegli("");
  assert.equal(eventi.length, 1);
  assert.equal(eventi[0].type, "config-changed");
  assert.equal("anno_scolastico" in eventi[0].detail.config, false);
});

test("the editor keeps the disabled selector and the configured year", () => {
  const { editor, eventi, mostrato, scegli } = editorAnni({ anno_scolastico: "25/26", selettore_anno: false });
  assert.equal(mostrato().valore, "2025");
  assert.doesNotMatch(editor.shadowRoot.innerHTML, /id="sel" checked/);
  scegli("");
  assert.equal(eventi[0].detail.config.selettore_anno, false);
  assert.equal("anno_scolastico" in eventi[0].detail.config, false);
});

test("the editor help matches the card with the year menu", () => {
  const { editor } = editorAnni({});
  const html = editor.shadowRoot.innerHTML;
  assert.match(html, /<option value="">Automatico \(anno in corso, se disponibile\)</);
  assert.match(html, /anche Automatico, ha la precedenza e resta nel browser/);
  assert.match(html, /altri anni del registro, senza un altro sensore/);
});

test("the editor help matches the card without the year menu", () => {
  const { editor } = editorAnni({ selettore_anno: false, voti: "sensor.cvv_dashboard_mario_0_voti" });
  const html = editor.shadowRoot.innerHTML;
  assert.match(html, /<option value="">Automatico \(ultimo anno dei sensori Voti\)</);
  assert.match(html, /ignora la scelta salvata nel browser/);
  assert.doesNotMatch(html, /anno in corso|richiedono un filtro/);
});

test("the editor help changes when the year menu is turned off", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const editor = new (definiti.get("cvv-dashboard-card-editor"))();
  const controlli = {};
  editor.shadowRoot.querySelector = (nome) => {
    const controllo = { addEventListener: (tipo, funzione) => { controllo[tipo] = funzione; } };
    controlli[nome] = controllo;
    return controllo;
  };
  editor.dispatchEvent = () => {};
  editor.setConfig({});
  controlli["#sel"].change({ target: { checked: false } });
  assert.match(editor.shadowRoot.innerHTML, /Automatico \(ultimo anno dei sensori Voti\)/);
});

test("without the year menu and a fixed year the card uses the latest sensor year", () => {
  const card = cardAnni({ selettore_anno: false }, "2025");
  card._hass.states["sensor.cvv_dashboard_mario_voti"].attributes.anno = "24/25";
  assert.equal(card._selezionaAnno().anno, 2024);
  assert.equal(card._htmlSelettore(), "");
});

test("a saved Automatic choice hides the menu of one year with a different fixed year", () => {
  const card = cardAnni({ anno_scolastico: "20/21" }, "auto");
  card._anniServer = [];
  assert.equal(card._htmlSelettore(), "");
});

test("an unavailable saved year hides the one-year menu and stays in the browser", async () => {
  const chiave = `${CHIAVE_ANNO_PANNELLO}giovanna`;
  const { pannello, memoria, apri } = pannelloConAnni({ [chiave]: "2024" });
  await apri("giovanna");
  assert.equal(pannello._card._htmlSelettore(), "");
  assert.equal(memoria.get(chiave), "2024");
});

function vistaVoti(vista, stato_dati, conRighe) {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  const items = conRighe ? [{ materia: "Materia", voto: "8", valore: 8, data: "2026-10-05" }] : [];
  const per_materia = conRighe ? [{ materia: "Materia", media: 8, voti: 1, insufficienze: 0 }] : [];
  return card[vista]({
    media: { state: conRighe ? "8" : "unknown", attributes: { per_materia, stato_dati } },
    voti: { state: String(items.length), attributes: { items, stato_dati } },
  });
}

for (const vista of ["_vistaVoti", "_vistaMedie"]) {
  test(`${vista}: retained grades have a message until a later valid read`, () => {
    assert.match(vistaVoti(vista, "conservato", true), /potrebbero non essere aggiornati[\s\S]*8/);
    assert.match(vistaVoti(vista, "conservato", false), /potrebbero non essere aggiornati[\s\S]*Nessun/);
    assert.doesNotMatch(vistaVoti(vista, "ok", true), /non riuscito|non disponibili/);
  });

  test(`${vista}: a failed first read is not an empty year`, () => {
    const errore = vistaVoti(vista, "errore", false);
    assert.match(errore, /Voti non disponibili/);
    assert.doesNotMatch(errore, /Nessun/);
    assert.match(vistaVoti(vista, "ok", false), /Nessun/);
  });
}

/**
 * A card with the unread-only filter on. Notice "7" of Mario is unread until the service reads it.
 * The answer of the service waits for "rispondi" or "fallisci".
 */
async function cartaConAvviso({ anno = 2026 } = {}) {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const bottone = (dataset) => ({
    dataset, textContent: "", closest: () => null,
    addEventListener(tipo, funzione) { if (tipo === "click") this.clic = funzione; },
  });
  const filtro = bottone({ filtro: "nonlette" });
  const apri = bottone({});
  const schede = { voti: bottone({ vista: "voti" }), bacheca: bottone({ vista: "bacheca" }) };
  card.shadowRoot.querySelectorAll = (s) => ({
    "[data-filtro]": [filtro], "[data-leggi]": [apri], ".tab": Object.values(schede),
  }[s] || []);
  const stato = { letto: false, richieste: [] };
  const hass = hassCon((msg) => {
    stato.richieste.push({ ...msg });
    const mostrato = msg.anno || 2026;
    const entry = msg.entity_id.includes("luigi") ? "entry_b" : "entry_a";
    const bacheca = {
      state: "1",
      attributes: {
        entry_id: mostrato === 2026 ? entry : `${entry}:${mostrato}`,
        anno_inizio: mostrato,
        // the same publication ID exists for each student and year
        items: [{
          pub_id: "7", titolo: "Avviso", attiva: true, testo: "x",
          letto: entry === "entry_a" && mostrato === anno ? stato.letto : true,
        }],
      },
    };
    return Promise.resolve({ ...RISPOSTA, anno: mostrato, anni: [2026, 2025], entita: { bacheca } });
  });
  hass.states["sensor.cvv_dashboard_luigi_voti"] = {
    ...sensoreVoti(), entity_id: "sensor.cvv_dashboard_luigi_voti",
  };
  hass.callService = () => new Promise((rispondi, fallisci) => {
    stato.rispondi = () => { stato.letto = true; rispondi({ response: { testo: "x" } }); };
    stato.fallisci = () => fallisci(new Error("refused"));
  });
  const attendi = () => new Promise((r) => setImmediate(r));
  const scegliAnno = async (valore) => {
    card._annoUtente = valore;
    card._impronta = null;
    card.hass = hass;
    await attendi();
  };
  card.setConfig({ account: "mario" });
  card.hass = hass;
  await attendi();
  if (anno !== 2026) await scegliAnno(anno);
  schede.bacheca.clic();
  filtro.clic();
  const [, entry, pubId, annoRighe] = card.shadowRoot.innerHTML.match(
    /data-entry="([^"]*)" data-leggi="([^"]*)" data-anno="([^"]*)"/
  );
  Object.assign(apri.dataset, { entry, leggi: pubId, anno: annoRighe });
  return {
    card, stato, apri, schede, attendi, scegliAnno,
    elencato: () => /class="tit">Avviso/.test(card.shadowRoot.innerHTML),
    /** Draws the card again with the data that the register now has. */
    async aggiorna() {
      card._impronta = null;
      card.hass = hass;
      await attendi();
    },
  };
}

test("an opened notice stays in the unread-only list while the context stays", async () => {
  const c = await cartaConAvviso();
  const clic = c.apri.clic();
  c.stato.rispondi();
  await clic;
  await c.aggiorna();
  assert.ok(c.elencato());
});

test("a read notice leaves the unread-only list after you leave the view and return", async () => {
  const c = await cartaConAvviso();
  const clic = c.apri.clic();
  c.stato.rispondi();
  await clic;
  await c.aggiorna();
  c.schede.voti.clic();
  c.schede.bacheca.clic();
  assert.ok(!c.elencato());
});

test("the open state does not pass to another student", async () => {
  const c = await cartaConAvviso();
  c.apri.clic();
  c.card.setConfig({ account: "luigi" });
  await c.attendi();
  assert.equal(c.card._aperteOra.size, 0);
  c.schede.bacheca.clic();
  assert.ok(!c.elencato());
});

test("the open state does not pass to another school year", async () => {
  const c = await cartaConAvviso();
  c.apri.clic();
  await c.scegliAnno(2025);
  assert.equal(c.card._aperteOra.size, 0);
  assert.ok(!c.elencato());
});

test("a card that leaves the page clears the open state", async () => {
  const c = await cartaConAvviso();
  c.apri.clic();
  c.card.disconnectedCallback();
  assert.equal(c.card._aperteOra.size, 0);
});

test("a late answer after a view change does not change the new view", async () => {
  const c = await cartaConAvviso();
  const clic = c.apri.clic();
  c.schede.voti.clic();
  const disegnato = c.card.shadowRoot.innerHTML;
  c.stato.rispondi();
  await clic;
  assert.equal(c.card.shadowRoot.innerHTML, disegnato);
  await c.aggiorna();
  c.schede.bacheca.clic();
  assert.ok(!c.elencato());
});

test("a late answer of an on-demand year loads its data again without a loading message", async () => {
  const c = await cartaConAvviso({ anno: 2025 });
  const clic = c.apri.clic();
  c.schede.voti.clic();
  const prima = c.stato.richieste.length;
  c.stato.rispondi();
  await clic;
  assert.doesNotMatch(c.card.shadowRoot.innerHTML, /Caricamento anno/);
  await c.attendi();
  assert.deepEqual(c.stato.richieste.slice(prima).map((m) => m.anno), [2025]);
});

test("a late answer after a change of student sends no data request", async () => {
  const c = await cartaConAvviso({ anno: 2025 });
  const clic = c.apri.clic();
  c.card.setConfig({ account: "luigi" });
  await c.scegliAnno(2025);
  const prima = c.stato.richieste.length;
  c.stato.rispondi();
  await clic;
  assert.equal(c.stato.richieste.length, prima);
});

test("a late failure does not remove the open state of a new context", async () => {
  const c = await cartaConAvviso();
  const vecchio = c.apri.clic();
  const fallisci = c.stato.fallisci;
  c.schede.voti.clic();
  c.schede.bacheca.clic();
  c.apri.clic();
  fallisci();
  await vecchio;
  assert.equal(c.card._aperteOra.size, 1);
});

function compitiConDate(righe) {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({});
  return card._vistaAgenda({ compiti: { attributes: { items: righe } } }, true);
}

const compito = (note, altro) => ({ inizio: "2999-01-01", materia: "Materia", note, tipo: "Compiti", ...altro });

test("the homework view shows a valid publication date", () => {
  const attesa = new Date("2026-10-01T00:00:00").toLocaleDateString("it-IT");
  for (const pubblicato of ["2026-10-01", "2026-10-01T09:00:00"]) {
    assert.ok(compitiConDate([compito("row", { pubblicato })]).includes(`Pubblicato: ${attesa}`));
  }
});

test("an invalid publication date does not hide a homework row", () => {
  const errate = [undefined, null, "", "abc", "2026-02-30", "2026-10-01junk", 5, true, { x: 1 }, ["2026-10-01"]];
  for (const pubblicato of errate) {
    const html = compitiConDate([compito("first row", { pubblicato }), compito("second row")]);
    assert.match(html, /first row[\s\S]*second row/);
    assert.doesNotMatch(html, /Pubblicato/);
  }
});

test("a start value that is not a text does not stop the homework view", () => {
  for (const inizio of [5, true, { x: 1 }, ["2999-01-01"]]) {
    const html = compitiConDate([compito("bad row", { inizio }), compito("good row")]);
    assert.match(html, /good row/);
    assert.doesNotMatch(html, /bad row/);
  }
});

/** Card at a fixed instant, with a browser time zone and a Home Assistant time zone. */
function conOrologio(istante, fusoBrowser, fusoHa, prova) {
  const precedente = process.env.TZ;
  process.env.TZ = fusoBrowser;
  try {
    const { contesto, definiti } = nuovoContesto();
    contesto.Date = class extends Date {
      constructor(...args) { super(...(args.length ? args : [istante])); }
    };
    carica(contesto);
    const card = new (definiti.get("cvv-dashboard-card"))();
    card.setConfig({});
    card._hass = { states: {}, config: { time_zone: fusoHa } };
    prova(card);
  } finally {
    if (precedente === undefined) delete process.env.TZ;
    else process.env.TZ = precedente;
  }
}

/** Automatic year, menu mark and Agenda must follow the same date. */
function controllaData(card, giorno, anno) {
  const elenco = [{ anno: 2026, etichetta: "26/27" }, { anno: 2025, etichetta: "25/26" }];
  card._elencoAnni = () => elenco;
  assert.equal(card._annoAutomatico(elenco), anno);
  const menu = card._htmlSelettore();
  assert.match(menu, new RegExp(`Automatico \\(${anno % 100}/`));
  assert.match(menu, new RegExp(`value="${anno}" [^>]*>[0-9/]+ · in corso`));
  const ieri = new Date(Date.parse(`${giorno}T00:00:00Z`) - 86400000).toISOString().slice(0, 10);
  const items = [{ inizio: ieri, note: "yesterday row" }, { inizio: giorno, note: "today row" }];
  const html = card._vistaAgenda({ agenda: { attributes: { items } } });
  assert.match(html, /today row/);
  assert.doesNotMatch(html, /yesterday row/);
}

// Instant, browser zone, Home Assistant zone, date in Home Assistant, school year.
// The browser date is always on the other side of the 1 September boundary.
for (const [istante, browser, ha, giorno, anno] of [
  ["2026-08-31T21:30:00Z", "Pacific/Auckland", "Europe/Rome", "2026-08-31", 2025],
  ["2026-08-31T22:30:00Z", "UTC", "Europe/Rome", "2026-09-01", 2026],
  ["2026-09-01T03:30:00Z", "UTC", "America/New_York", "2026-08-31", 2025],
  ["2026-09-01T04:30:00Z", "Pacific/Honolulu", "America/New_York", "2026-09-01", 2026],
]) {
  test(`the school year and the Agenda use the date ${giorno} of ${ha}`, () => {
    conOrologio(istante, browser, ha, (card) => controllaData(card, giorno, anno));
  });
}

for (const fuso of [undefined, "", "Not/AZone"]) {
  test(`without a usable time zone (${JSON.stringify(fuso)}) the browser gives the date`, () => {
    conOrologio("2026-08-31T22:30:00Z", "UTC", fuso,
      (card) => controllaData(card, "2026-08-31", 2025));
    conOrologio("2026-08-31T22:30:00Z", "Europe/Rome", fuso,
      (card) => controllaData(card, "2026-09-01", 2026));
  });
}

test("a change of school year closes the expanded rows", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ vista: "bacheca" });
  card.hass = hassCon(() => new Promise(() => {}));
  card._espansi.add("row");
  const voti = sensoreVoti();
  voti.attributes.anno = "25/26";
  card.hass = { states: { [voti.entity_id]: voti }, callWS: () => new Promise(() => {}) };
  assert.equal(card._espansi.size, 0);
});

test("a shared notice ID does not stay expanded for another account entry", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ vista: "bacheca" });
  const ent = (entry_id) => ({
    bacheca: { attributes: { entry_id, items: [{ pub_id: 1, titolo: "T", testo: "x".repeat(200), letto: true }] } },
  });
  card._espansi.add(card._vistaBacheca(ent("entry_a")).match(/data-chiave="([^"]*)"/)[1]
    .replaceAll("&quot;", '"'));
  assert.match(card._vistaBacheca(ent("entry_a")), />Riduci</);
  assert.match(card._vistaBacheca(ent("entry_b")), />Leggi tutto</);
});

test("notices with a repeated ID stay expanded on the right row after a new order", () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ vista: "bacheca" });
  const avviso = (titolo) => ({ pub_id: 1, titolo, testo: "x".repeat(200), letto: true });
  const disegna = (titoli) => card._vistaBacheca(
    { bacheca: { attributes: { entry_id: "entry_a", items: titoli.map(avviso) } } });
  const chiavi = (html) => [...html.matchAll(/data-chiave="([^"]*)"/g)]
    .map((m) => m[1].replaceAll("&quot;", '"'));
  const [primo, secondo] = chiavi(disegna(["Alfa", "Beta"]));
  assert.notEqual(primo, secondo);
  card._espansi.add(secondo);
  const html = disegna(["Beta", "Alfa"]);
  assert.deepEqual(chiavi(html), [secondo, primo]);
  assert.deepEqual([...html.matchAll(/>(Riduci|Leggi tutto)</g)].map((m) => m[1]),
    ["Riduci", "Leggi tutto"]);
});

/** callWS with promises that the test settles in the order it needs. */
function chiamateControllate() {
  const chiamate = [];
  const callWS = (msg) => new Promise((rispondi, fallisci) => chiamate.push({ msg, rispondi, fallisci }));
  return { chiamate, callWS };
}

const attendiRisposte = () => new Promise((r) => setImmediate(r));
const risposta = (nome) => ({ ...RISPOSTA, nome });

/** Card that requests A, then B, then A again: the two A requests have the same fingerprint. */
function cardConDueRichiesteUguali() {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const { chiamate, callWS } = chiamateControllate();
  const hass = hassCon(callWS);
  const altro = { ...sensoreVoti(), entity_id: "sensor.cvv_dashboard_luca_voti" };
  hass.states[altro.entity_id] = altro;
  card.setConfig({ account: "mario" });
  card.hass = hass;
  card.setConfig({ account: "luca" });
  card.setConfig({ account: "mario" });
  assert.equal(chiamate.length, 3);
  assert.equal(chiamate[0].msg.entity_id, chiamate[2].msg.entity_id);
  return { card, hass, chiamate };
}

test("an old success does not replace the data of a newer request", async () => {
  const { card, chiamate } = cardConDueRichiesteUguali();
  chiamate[2].rispondi(risposta("Nuovo"));
  await attendiRisposte();
  chiamate[0].rispondi(risposta("Vecchio"));
  await attendiRisposte();
  assert.equal(card._nome, "Nuovo");
});

test("an old error does not clear a newer successful result", async () => {
  const { card, chiamate } = cardConDueRichiesteUguali();
  chiamate[2].rispondi(risposta("Nuovo"));
  await attendiRisposte();
  const pagina = card.shadowRoot.innerHTML;
  chiamate[0].fallisci(new Error("old"));
  await attendiRisposte();
  assert.equal(card._nome, "Nuovo");
  assert.notEqual(card._datiEntita, null);
  assert.equal(card.shadowRoot.innerHTML, pagina);
});

test("an old answer that arrives first does not change the pending request", async () => {
  for (const chiudi of [(c) => c.rispondi(risposta("Vecchio")), (c) => c.fallisci(new Error("old"))]) {
    const { card, hass, chiamate } = cardConDueRichiesteUguali();
    chiudi(chiamate[0]);
    await attendiRisposte();
    assert.match(card.shadowRoot.innerHTML, /Caricamento anno/);
    // the same fingerprint sends no duplicate request
    card.hass = hass;
    assert.equal(chiamate.length, 3);
    chiamate[2].rispondi(risposta("Nuovo"));
    await attendiRisposte();
    assert.equal(card._nome, "Nuovo");
    card.hass = hass;
    assert.equal(chiamate.length, 3);
  }
});

test("a sensor that returns after a short absence is requested again", async () => {
  for (const config of [{}, { anno_scolastico: "26/27" }]) {
    const { contesto, definiti } = nuovoContesto();
    carica(contesto);
    const card = new (definiti.get("cvv-dashboard-card"))();
    const { chiamate, callWS } = chiamateControllate();
    const hass = hassCon(callWS);
    card.setConfig(config);
    card.hass = hass;
    card.hass = { states: {}, callWS };
    card.hass = hass;
    assert.equal(chiamate.length, 2);
    chiamate[1].rispondi(risposta("Nuovo"));
    await attendiRisposte();
    chiamate[0].fallisci(new Error("old"));
    await attendiRisposte();
    assert.equal(card._nome, "Nuovo");
    assert.notEqual(card._datiEntita, null);
  }
});

test("a year that is not available for a short time is requested again", async () => {
  const { contesto, definiti } = nuovoContesto();
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const { chiamate, callWS } = chiamateControllate();
  const voti = sensoreVoti();
  const passato = { ...sensoreVoti(), entity_id: "sensor.cvv_dashboard_mario_voti_2", attributes: { anno: "25/26" } };
  const completo = { states: { [voti.entity_id]: voti, [passato.entity_id]: passato }, callWS };
  card.setConfig({ anno_scolastico: "26/27" });
  card.hass = completo;
  chiamate[0].rispondi({ ...RISPOSTA, anni: [2025] });
  await attendiRisposte();
  const aggiornato = { ...voti, last_updated: "2026-10-02T10:00:00Z" };
  const nuovo = { states: { ...completo.states, [voti.entity_id]: aggiornato }, callWS };
  card.hass = nuovo;
  card.hass = { states: { [passato.entity_id]: passato }, callWS };
  assert.match(card.shadowRoot.innerHTML, /non configurato/);
  card.hass = nuovo;
  assert.equal(chiamate.length, 3);
});

/** Connected card with a fake clock, a fake minute timer and a fake page. */
async function cardConOrologio({ istante, config, giorni, anni = [2026] }) {
  const { contesto, definiti } = nuovoContesto();
  let adesso = istante;
  contesto.Date = class extends Date {
    constructor(...args) { super(...(args.length ? args : [adesso])); }
  };
  const timer = new Map();
  let id = 0;
  contesto.setInterval = (funzione) => { timer.set(++id, funzione); return id; };
  contesto.clearInterval = (n) => timer.delete(n);
  const pagina = new Set();
  contesto.document.addEventListener = (tipo, f) => { if (tipo === "visibilitychange") pagina.add(f); };
  contesto.document.removeEventListener = (tipo, f) => { if (tipo === "visibilitychange") pagina.delete(f); };
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const items = giorni.map((g) => ({ inizio: g, tipo: "compiti", note: `row ${g}` }));
  let richieste = 0;
  const hass = hassCon((msg) => {
    richieste += 1;
    const anno = msg.anno || anni[0];
    return Promise.resolve({
      nome: "Mario", anno, anni,
      entita: {
        media: { entity_id: "sensor.media", attributes: { anno: `${anno % 100}/${(anno + 1) % 100}` } },
        agenda: { entity_id: "sensor.agenda", attributes: { items, stato_dati: "ok" } },
      },
    });
  });
  hass.config = { time_zone: "Europe/Rome" };
  card.setConfig(config);
  card.connectedCallback();
  card.hass = hass;
  await attendiRisposte();
  return {
    card, hass, timer, pagina,
    richieste: () => richieste,
    ora: (nuovo) => { adesso = nuovo; },
    minuto: () => { for (const funzione of timer.values()) funzione(); },
    righe: () => [...card.shadowRoot.innerHTML.matchAll(/row (\d{4}-\d{2}-\d{2})/g)].map((m) => m[1]),
  };
}

const TRE_GIORNI = ["2026-10-09", "2026-10-10", "2026-10-11"];

for (const vista of ["agenda", "compiti"]) {
  test(`the open ${vista} view changes at local midnight without a sensor update`, async () => {
    // 23:59 in Rome
    const c = await cardConOrologio({ istante: "2026-10-09T21:59:00Z", config: { vista }, giorni: TRE_GIORNI });
    assert.deepEqual(c.righe(), TRE_GIORNI);
    // 00:01 in Rome
    c.ora("2026-10-09T22:01:00Z");
    c.minuto();
    assert.deepEqual(c.righe(), TRE_GIORNI.slice(1));
    assert.equal(c.richieste(), 1);
    // a normal sensor update gives the same rows
    const voti = { ...sensoreVoti(), last_updated: "2026-10-09T22:01:00Z" };
    c.card.hass = { ...c.hass, states: { [voti.entity_id]: voti } };
    await attendiRisposte();
    assert.deepEqual(c.righe(), TRE_GIORNI.slice(1));
    assert.equal(c.richieste(), 2);
  });
}

test("a hass update without a sensor change also draws the new day", async () => {
  const c = await cardConOrologio({ istante: "2026-10-09T21:59:00Z", config: { vista: "agenda" }, giorni: TRE_GIORNI });
  c.ora("2026-10-09T22:01:00Z");
  c.card.hass = { ...c.hass };
  assert.deepEqual(c.righe(), TRE_GIORNI.slice(1));
  assert.equal(c.richieste(), 1);
});

// Local midnight in Rome before and after each daylight-saving change.
for (const [nome, giorni, passi] of [
  ["autumn", ["2026-10-24", "2026-10-25", "2026-10-26"], [
    ["2026-10-24T21:59:00Z", 0], ["2026-10-24T22:01:00Z", 1],
    ["2026-10-25T22:59:00Z", 1], ["2026-10-25T23:01:00Z", 2],
  ]],
  ["spring", ["2027-03-27", "2027-03-28", "2027-03-29"], [
    ["2027-03-27T22:59:00Z", 0], ["2027-03-27T23:01:00Z", 1],
    ["2027-03-28T21:59:00Z", 1], ["2027-03-28T22:01:00Z", 2],
  ]],
]) {
  test(`the date changes at local midnight around the ${nome} daylight-saving change`, async () => {
    const c = await cardConOrologio({ istante: passi[0][0], config: { vista: "agenda" }, giorni });
    for (const [istante, passati] of passi) {
      c.ora(istante);
      c.minuto();
      assert.deepEqual(c.righe(), giorni.slice(passati), istante);
    }
    assert.equal(c.richieste(), 1);
  });
}

const FINE_ANNO = ["2026-06-01", "2026-08-31", "2026-09-01"];

test("on 1 September a fixed year becomes a completed year without a request", async () => {
  const c = await cardConOrologio({
    istante: "2026-08-31T21:59:00Z", config: { vista: "agenda", anno_scolastico: "25/26" },
    giorni: FINE_ANNO, anni: [2025],
  });
  assert.deepEqual(c.righe(), FINE_ANNO.slice(1));
  const prima = c.richieste();
  c.ora("2026-08-31T22:01:00Z");
  c.minuto();
  assert.deepEqual(c.righe(), FINE_ANNO);
  assert.equal(c.richieste(), prima);
});

test("on 1 September the automatic year selects the new school year", async () => {
  const c = await cardConOrologio({
    istante: "2026-08-31T21:59:00Z", config: { vista: "agenda" }, giorni: FINE_ANNO, anni: [2026, 2025],
  });
  const vecchio = { ...sensoreVoti(), entity_id: "sensor.cvv_dashboard_mario_2025_2026_voti", attributes: { anno: "25/26" } };
  c.card.hass = { ...c.hass, states: { ...c.hass.states, [vecchio.entity_id]: vecchio } };
  await attendiRisposte();
  assert.match(c.card.shadowRoot.innerHTML, /Automatico \(25\/26\)/);
  const prima = c.richieste();
  c.ora("2026-08-31T22:01:00Z");
  c.minuto();
  await attendiRisposte();
  assert.match(c.card.shadowRoot.innerHTML, /Automatico \(26\/27\)/);
  assert.deepEqual(c.righe(), ["2026-09-01"]);
  assert.equal(c.richieste(), prima + 1);
});

test("a view without dates does not draw again on a new day", async () => {
  const c = await cardConOrologio({ istante: "2026-10-09T21:59:00Z", config: { vista: "voti" }, giorni: TRE_GIORNI });
  c.card.shadowRoot.innerHTML = "open window";
  c.ora("2026-10-09T22:01:00Z");
  c.minuto();
  assert.equal(c.card.shadowRoot.innerHTML, "open window");
});

test("the card has one day timer and stops it when it leaves the page", async () => {
  const c = await cardConOrologio({ istante: "2026-10-09T21:59:00Z", config: { vista: "agenda" }, giorni: TRE_GIORNI });
  c.card.hass = { ...c.hass };
  c.card.connectedCallback();
  assert.equal(c.timer.size, 1);
  assert.equal(c.pagina.size, 1);
  c.card.disconnectedCallback();
  assert.equal(c.timer.size, 0);
  assert.equal(c.pagina.size, 0);
  c.ora("2026-10-09T22:01:00Z");
  c.card.connectedCallback();
  assert.deepEqual(c.righe(), TRE_GIORNI.slice(1));
  assert.equal(c.timer.size, 1);
  assert.equal(c.richieste(), 1);
});

test("a page that becomes visible again draws the new day", async () => {
  const c = await cardConOrologio({ istante: "2026-10-09T21:59:00Z", config: { vista: "compiti" }, giorni: TRE_GIORNI });
  c.ora("2026-10-10T22:01:00Z");
  for (const funzione of c.pagina) funzione();
  assert.deepEqual(c.righe(), TRE_GIORNI.slice(2));
  assert.equal(c.richieste(), 1);
});

/** A card with tabs. Each draw makes new tab buttons and removes the focus, as a browser does. */
function cartaConSchede({ config = {}, attributi = {} } = {}) {
  const { contesto, definiti } = nuovoContesto();
  const body = {};
  contesto.document.body = body;
  contesto.document.activeElement = body;
  carica(contesto);
  const card = new (definiti.get("cvv-dashboard-card"))();
  const radice = card.shadowRoot;
  let html = "";
  let schede = [];
  const fuochi = [];
  // tab row of 200 pixels with tabs of 50 pixels: not all tabs are in view
  let riga = null;
  Object.defineProperty(radice, "innerHTML", {
    get: () => html,
    set(valore) {
      html = valore;
      radice.activeElement = null;
      contesto.document.activeElement = body;
      schede = [...valore.matchAll(/<button type="button" class="tab [^>]*?data-vista="(\w+)"/g)].map(([, vista]) => ({
        dataset: { vista },
        ascolti: {},
        addEventListener(tipo, funzione) { this.ascolti[tipo] = funzione; },
        focus(opzioni) {
          radice.activeElement = this;
          fuochi.push({ vista, opzioni });
        },
      }));
      riga = schede.length ? { scrollLeft: 0, clientWidth: 200 } : null;
    },
  });
  radice.querySelectorAll = (s) => (s === ".tab" ? schede : []);
  radice.querySelector = (s) => {
    if (s === ".tabs") return riga;
    if (s !== ".tab.attivo") return null;
    const posto = schede.findIndex((b) => b.dataset.vista === card._vista);
    return posto < 0 ? null : { offsetLeft: posto * 50, offsetWidth: 50 };
  };
  const ent = {
    bacheca: { state: "3", attributes: { items: [] } },
    note: { state: "2", attributes: { da_leggere: 2, items: [] } },
    assenze: { state: "1", attributes: { da_giustificare: 1, items: [] } },
    ...attributi,
  };
  card.setConfig(config);
  card._datiEntita = ent;
  card._disegna(ent);
  const scheda = (vista) => schede.find((b) => b.dataset.vista === vista);
  /** The tab buttons of the markup: view, name, state and content. */
  const pulsanti = () => [...html.matchAll(/<button type="button" class="tab ([\s\S]*?)<\/button>/g)]
    .map(([, testo]) => ({
      testo,
      vista: testo.match(/data-vista="(\w+)"/)[1],
      nome: testo.match(/aria-label="([^"]*)"/)[1],
      scelta: testo.match(/aria-selected="(\w+)"/)[1],
      tab: testo.match(/tabindex="(-?\d)"/)[1],
    }));
  const premi = (vista, key, altri = {}) => {
    const evento = { key, fermato: false, preventDefault() { this.fermato = true; }, ...altri };
    scheda(vista).ascolti.keydown(evento);
    return evento;
  };
  return { card, contesto, radice, ent, scheda, pulsanti, premi, fuochi, riga: () => riga, html: () => html };
}

const NOMI_SCHEDE = [
  "Medie", "Voti", "Bacheca, 3 da leggere", "Agenda", "Annotazioni, 2 da leggere",
  "Scrutini", "Compiti", "Assenze e Ritardi, 1 da giustificare", "Colloqui",
];

/** Tells if the style rules hide the label of a tab at a card width. */
function etichettaNascosta(html, larghezza, attiva) {
  let nascosta = false;
  for (const [, massimo, regole] of html.matchAll(/@container \(max-width: (\d+)px\) \{([\s\S]*?)\n  \}/g)) {
    if (larghezza > Number(massimo)) continue;
    if (/\n    \.tab \.etichetta \{ display: none; \}/.test(regole)) nascosta = true;
    const scelta = regole.match(/\.tab\.attivo \.etichetta \{ display: (\w+); \}/);
    if (attiva && scelta) nascosta = scelta[1] === "none";
  }
  return nascosta;
}

for (const [larghezza, altreNascoste, attivaNascosta] of [[300, true, true], [460, true, false], [461, false, false]]) {
  test(`each tab keeps its name at a width of ${larghezza} pixels`, () => {
    const c = cartaConSchede();
    assert.equal(etichettaNascosta(c.html(), larghezza, false), altreNascoste);
    assert.equal(etichettaNascosta(c.html(), larghezza, true), attivaNascosta);
    // the name is an attribute of the button: a hidden label does not change it
    assert.deepEqual(c.pulsanti().map((p) => p.nome), NOMI_SCHEDE);
    for (const p of c.pulsanti()) assert.match(p.testo, /<span class="glifo" aria-hidden="true">/);
  });
}

test("a tab without a count has only the view name", () => {
  const c = cartaConSchede({
    attributi: { bacheca: { state: "unavailable", attributes: {} }, note: undefined, assenze: undefined },
  });
  const nomi = c.pulsanti().map((p) => p.nome);
  assert.deepEqual([nomi[2], nomi[4], nomi[7]], ["Bacheca", "Annotazioni", "Assenze e Ritardi"]);
});

test("the tabs use the tablist pattern and expose the selected view", () => {
  const c = cartaConSchede();
  const controlla = (vista) => {
    assert.match(c.html(), /<div class="tabs" role="tablist" aria-label="Viste">/);
    for (const p of c.pulsanti()) {
      assert.match(p.testo, /role="tab"/);
      assert.match(p.testo, new RegExp(`id="scheda-${p.vista}" aria-controls="pannello-vista"`));
      assert.equal(p.scelta, String(p.vista === vista));
      assert.equal(p.tab, p.vista === vista ? "0" : "-1");
    }
    assert.match(c.html(),
      new RegExp(`role="tabpanel" id="pannello-vista" aria-labelledby="scheda-${vista}" tabindex="0"`));
  };
  controlla("medie");
  c.scheda("agenda").ascolti.click();
  controlla("agenda");
});

test("a card with one view has no tab roles", () => {
  const c = cartaConSchede({ config: { vista: "voti" } });
  assert.doesNotMatch(c.html(), /role="tab(list|panel)?"/);
});

test("Enter and Space click a tab and the focus stays on that tab", () => {
  const c = cartaConSchede();
  c.scheda("voti").focus();
  // the browser turns Enter and Space on a button into a click: the key handler must not stop them
  for (const tasto of ["Enter", " ", "Tab"]) assert.equal(c.premi("voti", tasto).fermato, false);
  const prima = c.scheda("voti");
  prima.ascolti.click();
  assert.equal(c.card._vista, "voti");
  assert.notEqual(c.radice.activeElement, prima);
  assert.equal(c.radice.activeElement, c.scheda("voti"));
});

test("arrow keys, Home and End select a tab and move the focus to it", () => {
  const c = cartaConSchede();
  c.scheda("medie").focus();
  let vista = "medie";
  for (const [tasto, arrivo] of [
    ["ArrowRight", "voti"], ["ArrowLeft", "medie"], ["ArrowLeft", "colloqui"],
    ["ArrowRight", "medie"], ["End", "colloqui"], ["Home", "medie"],
  ]) {
    assert.equal(c.premi(vista, tasto).fermato, true);
    vista = arrivo;
    assert.equal(c.card._vista, vista);
    assert.equal(c.radice.activeElement, c.scheda(vista));
    // the focus does not scroll the page
    assert.equal(c.fuochi.at(-1).opzioni.preventScroll, true);
  }
  assert.equal(c.premi("medie", "ArrowRight", { altKey: true }).fermato, false);
  assert.equal(c.card._vista, "medie");
});

test("the tab row scrolls to the tab that the keyboard selects", () => {
  const c = cartaConSchede();
  c.scheda("medie").focus();
  c.premi("medie", "End");
  assert.equal(c.riga().scrollLeft, 250);
  c.premi("colloqui", "ArrowLeft");
  assert.equal(c.riga().scrollLeft, 250);
  c.premi("assenze", "Home");
  assert.equal(c.riga().scrollLeft, 0);
});

test("Home on the first tab scrolls the tab row back to it", () => {
  const c = cartaConSchede();
  c.scheda("medie").focus();
  c.riga().scrollLeft = 250;
  c.premi("medie", "Home");
  assert.equal(c.riga().scrollLeft, 0);
});

test("the tab row keeps the selected tab in view after a click", () => {
  const c = cartaConSchede();
  c.riga().scrollLeft = 250;
  c.scheda("colloqui").ascolti.click();
  assert.equal(c.riga().scrollLeft, 250);
});

test("new data does not move the tab row", () => {
  const c = cartaConSchede();
  c.riga().scrollLeft = 120;
  c.card._disegna(c.ent);
  assert.equal(c.riga().scrollLeft, 120);
});

test("the tab row shows the selected tab after a loading message", () => {
  const c = cartaConSchede();
  c.scheda("colloqui").ascolti.click();
  c.card._mostraMessaggio("Caricamento…");
  c.card._disegna(c.ent);
  assert.equal(c.riga().scrollLeft, 250);
});

test("a redraw keeps the focus on the tab and does not scroll the page", () => {
  const c = cartaConSchede();
  c.scheda("medie").focus();
  c.card._disegna(c.ent);
  assert.equal(c.radice.activeElement, c.scheda("medie"));
  assert.equal(c.fuochi.at(-1).opzioni.preventScroll, true);
});

test("the focus returns to the tab after a loading message", () => {
  const c = cartaConSchede();
  c.scheda("medie").focus();
  c.card._mostraMessaggio("Caricamento…");
  c.card._mostraMessaggio("Caricamento…");
  c.card._disegna(c.ent);
  assert.equal(c.radice.activeElement, c.scheda("medie"));
});

test("a redraw does not take the focus from another element", () => {
  const c = cartaConSchede();
  c.card._disegna(c.ent);
  assert.equal(c.fuochi.length, 0);
  c.scheda("medie").focus();
  c.card._mostraMessaggio("Caricamento…");
  c.contesto.document.activeElement = {};
  c.card._disegna(c.ent);
  assert.equal(c.radice.activeElement, null);
});
