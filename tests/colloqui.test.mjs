// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Sythos <sythos@gmail.com>
// Author: Sythos <sythos@gmail.com>
//
// Tests of the Colloqui view of the card. They use made-up data only.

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

function nuovaScheda(items, stato = "ok") {
  const definiti = new Map();
  class Elemento {
    attachShadow() {
      this.shadowRoot = { innerHTML: "", querySelector: () => null, querySelectorAll: () => [] };
      return this.shadowRoot;
    }
    addEventListener(tipo, funzione) { (this.ascoltatori ||= {})[tipo] = funzione; }
    setAttribute() {}
    getAttribute() {}
    appendChild(n) { (this.childNodes ||= []).push(n); return n; }
  }
  const contesto = {
    HTMLElement: Elemento,
    customElements: { get: (n) => definiti.get(n), define: (n, c) => definiti.set(n, c) },
    window: { customCards: [] },
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    document: {
      createElement: () => new Elemento(),
      createDocumentFragment: () => ({
        childNodes: [],
        appendChild(n) { this.childNodes.push(n); return n; },
      }),
      createTextNode: (testo) => ({ testo }),
    },
    console: { info() {}, error() {}, warn() {}, log() {} },
    URL,
  };
  vm.createContext(contesto);
  vm.runInContext(`(function () {\n${CODICE}\n})();`, contesto, { filename: FILE });
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ vista: "colloqui" });
  const ent = { colloqui: { state: "1", attributes: { items, stato_dati: stato, dal: giorno(0), al: giorno(27) } } };
  return { card, ent, finestra: contesto.window };
}

function giorno(spostamento) {
  const d = new Date();
  d.setDate(d.getDate() + spostamento);
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join("-");
}

test("the talks view shows both statuses in date order and hides a day outside the range", () => {
  const { card, ent } = nuovaScheda([
    { data: giorno(3), ora_inizio: "10:00", docente: "Docente B", stato: "prenotato", aula: "Aula 5" },
    { data: giorno(1), ora_inizio: "09:00", docente: "Docente A", stato: "disponibile" },
    { data: giorno(28), ora_inizio: "09:00", docente: "Docente Fuori", stato: "disponibile" },
  ]);
  const html = card._vistaColloqui(ent);
  assert.match(html, /Docente A/);
  assert.match(html, /Disponibile/);
  assert.match(html, /Prenotato/);
  assert.match(html, /Docente B/);
  assert.match(html, /Aula 5/);
  assert.doesNotMatch(html, /Docente Fuori/);
  assert.ok(html.indexOf("Disponibile") < html.indexOf("Prenotato"));
  // the free slot opens the official page; the booked row opens its details
  assert.equal((html.match(/<button/g) || []).length, 2);
  assert.equal((html.match(/data-colloquio=/g) || []).length, 1);
  assert.equal((html.match(/data-apri-colloquio=/g) || []).length, 1);
});

test("the talks view shows the subject and an official link for a free slot", () => {
  const { card, ent } = nuovaScheda([
    { data: giorno(1), ora_inizio: "09:00", docente: "Docente A", materia: "Materia X", stato: "disponibile",
      link: "https://evil.example.org/x" },
  ]);
  const html = card._vistaColloqui(ent);
  assert.match(html, /Docente A – Materia X/);
  assert.match(html, /data-apri-colloquio="https:\/\/web\.spaggiari\.eu\/"/);
  assert.equal(card._linkColloqui("http://web.spaggiari.eu/a"), "https://web.spaggiari.eu/");
  assert.equal(card._linkColloqui("https://web.spaggiari.eu/p?x=1"), "https://web.spaggiari.eu/p?x=1");
});

test("a free slot opens the page of the configured server", () => {
  const { card, ent } = nuovaScheda([
    { data: giorno(1), ora_inizio: "09:00", docente: "Docente A", stato: "disponibile",
      link: "https://evil.example.org/x" },
  ]);
  ent.colloqui.attributes.server = "web.spaggiari.sm";
  assert.match(card._vistaColloqui(ent), /data-apri-colloquio="https:\/\/web\.spaggiari\.sm\/"/);
  assert.equal(card._linkColloqui("https://web.spaggiari.sm/p"), "https://web.spaggiari.sm/p");
  ent.colloqui.attributes.server = "evil.example.org";
  assert.match(card._vistaColloqui(ent), /data-apri-colloquio="https:\/\/web\.spaggiari\.eu\/"/);
});

test("the talks view shows a data error state", () => {
  const { card, ent } = nuovaScheda([], "errore_dati");
  assert.match(card._vistaColloqui(ent), /Errore dati/);
});

test("the talks view includes today and day 27 and hides day 28", () => {
  const { card, ent } = nuovaScheda([
    { data: giorno(0), docente: "Oggi", stato: "disponibile" },
    { data: giorno(27), docente: "Ultimo", stato: "disponibile" },
    { data: giorno(28), docente: "Troppo", stato: "disponibile" },
  ]);
  const html = card._vistaColloqui(ent);
  assert.match(html, /Oggi/);
  assert.match(html, /Ultimo/);
  assert.doesNotMatch(html, /Troppo/);
});

test("the talks view shows only safe links and escapes the text", () => {
  const base = { data: giorno(1), ora_inizio: "09:00", stato: "prenotato" };
  const cattivo = nuovaScheda([
    { ...base, docente: "<img src=x onerror=1>", link: "javascript:alert(1)", aula: "<b>A</b>" },
  ]);
  const html = cattivo.card._vistaColloqui(cattivo.ent);
  assert.doesNotMatch(html, /<img/);
  assert.doesNotMatch(html, /<b>A<\/b>/);
  assert.doesNotMatch(html, /javascript:/);
  assert.doesNotMatch(html, /<a /);
  // a booked link is never written in the HTML; the card asks the server for it
  const buono = nuovaScheda([{ ...base, id: "7", docente: "D", ha_link: true, link: "https://example.org/m" }]);
  const htmlBuono = buono.card._vistaColloqui(buono.ent);
  assert.doesNotMatch(htmlBuono, /href=/);
  assert.doesNotMatch(htmlBuono, /example\.org/);
  assert.match(htmlBuono, /data-talk="7"/);
  assert.equal(buono.card._linkRiunione("https://example.org/m"), "https://example.org/m");
  assert.equal(buono.card._linkRiunione("http://example.org/m"), "http://example.org/m");
  assert.equal(buono.card._linkRiunione("javascript:alert(1)"), "");
  assert.equal(buono.card._linkRiunione("ftp://example.org/m"), "");
  assert.equal(buono.card._linkRiunione("https://exa mple.org"), "");
  assert.equal(buono.card._linkRiunione(""), "");
  const libero = nuovaScheda([
    { data: giorno(1), ora_inizio: "09:00", stato: "disponibile", docente: "<img src=x onerror=1>" },
  ]);
  const htmlLibero = libero.card._vistaColloqui(libero.ent);
  assert.doesNotMatch(htmlLibero, /<img/);
  assert.match(htmlLibero, /&lt;img/);
});

test("the talks view shows the empty, error and not available states", () => {
  const vuota = nuovaScheda([]);
  assert.match(vuota.card._vistaColloqui(vuota.ent), /Nessun colloquio disponibile nei prossimi 28 giorni/);
  const errore = nuovaScheda([], "errore");
  assert.match(errore.card._vistaColloqui(errore.ent), /Colloqui non disponibili/);
  const assente = nuovaScheda([], "non_disponibile");
  assert.match(assente.card._vistaColloqui(assente.ent), /Funzione non disponibile per questo account/);
});

test("a booked talk shows its status and, in the details, the safe fields", () => {
  const { card, ent } = nuovaScheda([
    { id: "5", data: giorno(1), ora_inizio: "09:00", ora_fine: "09:10", docente: "Docente Z",
      materia: "Materia X, Materia Y", stato: "prenotato", aula: "Aula 1", modalita: "distanza",
      ha_link: false, dati: "" },
  ]);
  const html = card._vistaColloqui(ent);
  assert.match(html, /Prenotato/);
  assert.match(html, /data-colloquio="5"/);
  assert.match(html, /Docente Z/);
  assert.match(html, /Materia X, Materia Y/);
  assert.match(html, /09:00–09:10/);
  assert.match(html, /Aula 1/);
  assert.match(html, /a distanza/);
  assert.doesNotMatch(html, /link-riunione/);
  assert.match(html, /<div class="dettagli" hidden>/);
});

test("a partial booked talk with no end time keeps its known fields", () => {
  const { card, ent } = nuovaScheda([
    { id: "7", data: giorno(1), ora_inizio: "09:00", ora_fine: "", docente: "Docente Z",
      stato: "prenotato", aula: "Aula 1", dati: "parziali" },
  ]);
  const html = card._vistaColloqui(ent);
  assert.match(html, /Prenotato \(dati parziali\)/);
  assert.match(html, /<span class="ora">Inizio 09:00<\/span>/);
  assert.match(html, /Docente Z/);
  assert.match(html, /Aula 1/);
});

test("a lone time has a label in the row and in the details, and no time is invented", () => {
  const casi = [
    ["", "09:10", "Fine 09:10"],
    ["09:00", "", "Inizio 09:00"],
    ["09:00", "09:10", "09:00–09:10"],
    ["", "", ""],
  ];
  for (const stato of ["prenotato", "disponibile"]) {
    for (const [ora_inizio, ora_fine, atteso] of casi) {
      const { card, ent } = nuovaScheda([
        { id: "1", data: giorno(1), ora_inizio, ora_fine, docente: "Docente Z", stato },
      ]);
      const html = card._vistaColloqui(ent);
      assert.equal(html.match(/<span class="ora">(.*?)<\/span>/)[1], atteso);
      if (stato !== "prenotato") continue;
      const dettaglio = html.match(/<strong>Orario:<\/strong> (.*?)<\/div>/);
      assert.equal(dettaglio ? dettaglio[1] : "", atteso);
    }
  }
});

test("the card shows the mode of each booked row and no default for an unknown mode", () => {
  const base = { data: giorno(1), ora_inizio: "09:00", docente: "Docente Z", stato: "prenotato", dati: "" };
  const { card, ent } = nuovaScheda([
    { ...base, id: "1", modalita: "presenza" },
    { ...base, id: "2", modalita: "distanza" },
    { ...base, id: "3", modalita: "" },
  ]);
  const html = card._vistaColloqui(ent);
  assert.equal((html.match(/in presenza/g) || []).length, 1);
  assert.equal((html.match(/a distanza/g) || []).length, 1);
  assert.equal((html.match(/Modalità/g) || []).length, 2);
});

test("a partial booked talk shows a clear status and does not hide the other rows", () => {
  const { card, ent } = nuovaScheda([
    { id: "", data: "", ora_inizio: "", stato: "prenotato", dati: "parziali" },
    { id: "6", data: giorno(2), ora_inizio: "10:00", docente: "Docente V", stato: "prenotato", dati: "" },
  ]);
  const html = card._vistaColloqui(ent);
  assert.match(html, /Prenotato \(dati parziali\)/);
  assert.match(html, /Docente V/);
  assert.ok(html.indexOf("Docente V") < html.indexOf("dati parziali"));
});

test("the card asks for the meeting link only when the row opens and sends no write command", async () => {
  const { card, ent } = nuovaScheda([]);
  const chiamate = [];
  card._hass = {
    callWS: (msg) => {
      chiamate.push(msg);
      return Promise.resolve({ link: "https://example.org/m" });
    },
  };
  card._entitaCard = "sensor.voti_test";
  const figli = [];
  const box = { dataset: { talk: "9" }, appendChild: (a) => figli.push(a) };
  card._caricaLinkColloquio(box, ent);
  card._caricaLinkColloquio(box, ent);
  await new Promise((r) => setImmediate(r));
  assert.equal(chiamate.length, 1);
  assert.deepEqual(
    { ...chiamate[0] },
    { type: "cvv_dashboard/talk_link", entity_id: "sensor.voti_test", talk_id: "9" }
  );
  assert.equal(figli.length, 1);
  assert.equal(figli[0].href, "https://example.org/m");
  assert.equal(figli[0].rel, "noopener noreferrer");
  assert.doesNotMatch(CODICE, /cvv_dashboard\/(book|cancel|delete|edit|message)/);
});

test("the link request carries the displayed year only when it is not the configured one", async () => {
  const { card, ent } = nuovaScheda([]);
  const chiamate = [];
  card._hass = { callWS: (msg) => { chiamate.push(msg); return Promise.resolve({ link: "" }); } };
  card._entitaCard = "sensor.voti_test";
  card._annoLink = 2026;
  card._caricaLinkColloquio({ dataset: { talk: "1" }, appendChild() {} }, ent);
  card._annoLink = null;
  card._caricaLinkColloquio({ dataset: { talk: "2" }, appendChild() {} }, ent);
  await new Promise((r) => setImmediate(r));
  assert.equal(chiamate[0].anno, 2026);
  assert.equal("anno" in chiamate[1], false);
});

test("a redraw asks again for the link of the rows that are already open", () => {
  const { card, ent } = nuovaScheda([]);
  let selettore = "";
  card.shadowRoot = {
    querySelectorAll: (s) => { selettore = s; return [{ dataset: { talk: "3" } }]; },
  };
  const chiamati = [];
  card._caricaLinkColloquio = (box) => chiamati.push(box.dataset.talk);
  card._caricaLinkAperti(ent);
  assert.match(selettore, /\.dettagli:not\(\[hidden\]\) \.link-riunione/);
  assert.deepEqual(chiamati, ["3"]);
});

test("a booked talk without a date stays visible after the free slots", () => {
  const { card, ent } = nuovaScheda([
    { stato: "prenotato", data: "", ora_inizio: "" },
    { data: giorno(1), ora_inizio: "09:00", docente: "Docente A", stato: "disponibile" },
  ]);
  const html = card._vistaColloqui(ent);
  assert.match(html, /Prenotato/);
  assert.ok(html.indexOf("Docente A") < html.indexOf("Prenotato"));
  assert.doesNotMatch(html, /Nessun colloquio disponibile/);
});

test("a message keeps the characters that belong to its address and links only http and https", () => {
  const { card } = nuovaScheda([]);
  const leggi = (testo) =>
    Array.from(card._nodiMessaggio(testo).childNodes).map((n) =>
      n.href !== undefined ? { href: n.href, target: n.target, rel: n.rel } : n.testo
    );
  const link = (href) => ({ href, target: "_blank", rel: "noopener noreferrer" });
  assert.deepEqual(leggi("see https://example.org/meeting(room)"), ["see ", link("https://example.org/meeting(room)")]);
  assert.deepEqual(leggi("(https://example.org/a)"), ["(", link("https://example.org/a"), ")"]);
  assert.deepEqual(leggi("https://example.org/join?token=abc!"), [link("https://example.org/join?token=abc!")]);
  assert.deepEqual(leggi("Go to https://example.org/x."), ["Go to ", link("https://example.org/x"), "."]);
  assert.deepEqual(leggi("https://example.org/a), more"), [link("https://example.org/a"), "), more"]);
  assert.deepEqual(leggi("javascript:alert(1)"), ["javascript:alert(1)"]);
  assert.deepEqual(leggi("<b>x</b>"), ["<b>x</b>"]);
});

// flat text of a node made by the card: "[label] text <link:href>"
function testoNodo(n) {
  if (n.testo !== undefined) return n.testo;
  if (n.href !== undefined) return `<link:${n.href}>`;
  if (n.textContent !== undefined) return n.textContent;
  return (n.childNodes || []).map(testoNodo).join("");
}

async function messaggiDi(risposta) {
  const { card, ent } = nuovaScheda([]);
  card._hass = { callWS: () => Promise.resolve(risposta) };
  card._entitaCard = "sensor.voti_test";
  const box = { dataset: { talk: "9" }, childNodes: [], appendChild(n) { this.childNodes.push(n); return n; } };
  card._caricaLinkColloquio(box, ent);
  await new Promise((r) => setImmediate(r));
  return box.childNodes.filter((n) => n.className === "messaggio-colloquio");
}

test("the details of a booked row show each message with the sender label, in source order", async () => {
  const blocchi = await messaggiDi({
    link: "",
    messages: [
      { da: "docente", testo: "Text A https://example.org/a" },
      { da: "genitore", testo: "Text B" },
    ],
  });
  assert.deepEqual(blocchi.map(testoNodo), [
    "Messaggio del docente: Text A <link:https://example.org/a>",
    "Messaggio del genitore: Text B",
  ]);
  const a = blocchi[0].childNodes[2].childNodes.find((n) => n.href !== undefined);
  assert.equal(a.target, "_blank");
  assert.equal(a.rel, "noopener noreferrer");
  // a click on the link does not reach the row, so the details stay open
  let arrivato = true;
  a.ascoltatori.click({ stopPropagation: () => { arrivato = false; } });
  assert.equal(arrivato, false);
});

test("the details show no message block when the source has no usable message", async () => {
  for (const risposta of [
    { link: "" },
    { link: "", messages: [] },
    { link: "", messages: null },
    { link: "", messages: [null, {}, { da: "docente" }, { da: "docente", testo: "   " }, { da: "docente", testo: 5 }] },
  ]) {
    assert.equal((await messaggiDi(risposta)).length, 0, JSON.stringify(risposta));
  }
});

test("a message with HTML or an unsafe scheme stays text and creates no link", async () => {
  const blocchi = await messaggiDi({
    link: "",
    messages: [
      { da: "docente", testo: "<img src=x onerror=alert(1)> javascript:alert(1) data:text/html,x file:///etc/x" },
      { da: "docente", testo: "http://" },
    ],
  });
  const tutti = blocchi.map(testoNodo).join("|");
  assert.doesNotMatch(tutti, /<link:/);
  assert.match(tutti, /<img src=x onerror=alert\(1\)> javascript:alert\(1\)/);
});

test("a booked row with a message and no meeting link has a container for the details", () => {
  const { card, ent } = nuovaScheda([
    { stato: "prenotato", id: "9", data: giorno(1), ora_inizio: "09:00", docente: "Docente A", ha_link: false, ha_messaggi: true },
    { stato: "prenotato", id: "8", data: giorno(2), ora_inizio: "09:00", docente: "Docente B", ha_link: false, ha_messaggi: false },
  ]);
  const html = card._vistaColloqui(ent);
  assert.match(html, /data-talk="9"/);
  assert.doesNotMatch(html, /data-talk="8"/);
  // the attributes of the row never carry the text of a message
  assert.doesNotMatch(html, /Messaggio del/);
});

test("two booked talks of one frame give two rows with their own keys", () => {
  const { card, ent } = nuovaScheda([
    { stato: "prenotato", id: "1", frame_id: "7", data: giorno(1), ora_inizio: "09:00", docente: "Docente A", ha_link: false },
    { stato: "prenotato", id: "2", frame_id: "7", data: giorno(1), ora_inizio: "09:10", docente: "Docente A", ha_link: false },
  ]);
  const html = card._vistaColloqui(ent);
  assert.equal((html.match(/data-colloquio="/g) || []).length, 2);
  assert.match(html, /data-colloquio="1"/);
  assert.match(html, /data-colloquio="2"/);
  assert.doesNotMatch(html, /data-colloquio="7"/);
});

test("only the selected booked row is open", () => {
  const { card, ent } = nuovaScheda([
    { stato: "prenotato", id: "1", frame_id: "7", data: giorno(1), ora_inizio: "09:00", docente: "Docente A", ha_link: false },
    { stato: "prenotato", id: "2", frame_id: "7", data: giorno(1), ora_inizio: "09:10", docente: "Docente A", ha_link: false },
  ]);
  conChiamate(card);
  disegna(card, ent)[1].clic();
  const html = card._vistaColloqui(ent);
  assert.equal((html.match(/aria-expanded="true"/g) || []).length, 1);
  assert.match(html, /data-colloquio="2" aria-expanded="true"/);
  assert.match(html, /data-colloquio="1" aria-expanded="false"/);
});

test("saved rows carry a stale notice after a failed read, until a valid refresh", () => {
  const righe = [
    { data: giorno(1), ora_inizio: "09:00", docente: "Docente A", stato: "disponibile" },
    { id: "5", data: giorno(2), ora_inizio: "10:00", docente: "Docente B", stato: "prenotato" },
  ];
  for (const [stato, causa] of [["errore", /Aggiornamento non riuscito/], ["errore_dati", /Errore dati/]]) {
    const { card, ent } = nuovaScheda(righe, stato);
    const vecchia = card._vistaColloqui(ent);
    assert.match(vecchia, causa);
    assert.match(vecchia, /Questi dati possono non essere aggiornati/);
    assert.match(vecchia, /Docente A/);
    assert.match(vecchia, /Docente B/);
    assert.match(vecchia, />Non aggiornato</);
    assert.match(vecchia, /Prenotato \(non aggiornato\)/);
    assert.doesNotMatch(vecchia, /Disponibile/);

    ent.colloqui.attributes.stato_dati = "ok";
    const nuova = card._vistaColloqui(ent);
    assert.doesNotMatch(nuova, /avviso-colloqui|[Nn]on aggiornat/);
    assert.match(nuova, />Disponibile</);
  }
});

/** Draws the card and returns the booked-row buttons of the HTML, with their click handlers. */
function disegna(card, ent) {
  let bottoni = [];
  card.shadowRoot.querySelectorAll = (s) => {
    if (s !== "[data-colloquio]") return [];
    const trovati = card.shadowRoot.innerHTML.matchAll(
      /data-chiave="([^"]*)" data-colloquio="([^"]*)" aria-expanded="(true|false)"/g);
    bottoni = [...trovati].map(([, chiave, colloquio, aperto]) => {
      const link = { dataset: { talk: colloquio }, appendChild: (n) => (link.figli ||= []).push(n) };
      const dettagli = { hidden: aperto !== "true", querySelector: () => link };
      return {
        aperto: aperto === "true",
        link,
        dettagli,
        dataset: { chiave: chiave.replaceAll("&quot;", '"'), colloquio },
        parentElement: { querySelector: () => dettagli },
        setAttribute(n, v) { this.aperto = v === "true"; },
        addEventListener(tipo, funzione) { this.clic = funzione; },
      };
    });
    return bottoni;
  };
  card._disegna(ent);
  return bottoni;
}

const prenotato = (extra = {}) =>
  ({ id: "1", stato: "prenotato", data: giorno(1), ora_inizio: "09:00", docente: "Docente A", ha_link: true, ...extra });

function conChiamate(card, risposta = () => Promise.resolve({ link: "" })) {
  const chiamate = [];
  card._hass = { states: {}, callWS: (msg) => { chiamate.push(msg); return risposta(); } };
  card._entitaCard = "sensor.voti_test";
  return chiamate;
}

test("a click opens and closes a booked row, and a redraw keeps the choice", () => {
  const { card, ent } = nuovaScheda([prenotato()]);
  const chiamate = conChiamate(card);
  let [riga] = disegna(card, ent);
  assert.equal(chiamate.length, 0);
  riga.clic();
  assert.equal(riga.aperto, true);
  assert.equal(chiamate.length, 1);
  [riga] = disegna(card, ent);
  assert.equal(riga.aperto, true);
  riga.clic();
  assert.equal(riga.aperto, false);
  [riga] = disegna(card, ent);
  assert.equal(riga.aperto, false);
});

test("an open row does not stay open for another student, account entry or year", () => {
  const cambi = {
    student: (card) => card.setConfig({ vista: "colloqui", account: "luigi" }),
    entity: (card, ent) => { ent.colloqui.entity_id = "sensor.cvv_dashboard_luigi_colloqui"; },
    entry: (card, ent) => { ent.colloqui.attributes.entry_id = "entry_b"; },
    year: (card) => { card._annoContesto = 2025; },
  };
  for (const [nome, cambia] of Object.entries(cambi)) {
    const { card, ent } = nuovaScheda([prenotato()]);
    const chiamate = conChiamate(card);
    disegna(card, ent)[0].clic();
    cambia(card, ent);
    card._hass = { states: {}, callWS: (msg) => { chiamate.push(msg); return Promise.resolve({}); } };
    const [riga] = disegna(card, ent);
    assert.equal(riga.aperto, false, nome);
    assert.equal(chiamate.length, 1, nome);
  }
});

test("a new order of rows without an ID keeps the open state on the same row", () => {
  const riga = (docente) => prenotato({ id: "", docente, ha_link: false });
  const { card, ent } = nuovaScheda([riga("Docente A"), riga("Docente B")]);
  disegna(card, ent)[0].clic();
  // a new row comes before the two rows: each position now holds another row
  ent.colloqui.attributes.items = [riga("Docente B"), riga("Docente A"), prenotato({ id: "", ora_inizio: "08:00" })];
  const html = (disegna(card, ent), card.shadowRoot.innerHTML);
  const aperte = [...html.matchAll(/aria-expanded="true">(.*?)<\/button>/gs)];
  assert.equal(aperte.length, 1);
  assert.match(aperte[0][1], /Docente A/);
  assert.match(aperte[0][1], /09:00/);
});

test("two equal rows without an ID open one at a time", () => {
  const uguale = prenotato({ id: "", ha_link: false });
  const { card, ent } = nuovaScheda([uguale, { ...uguale }]);
  disegna(card, ent)[1].clic();
  assert.deepEqual(disegna(card, ent).map((r) => r.aperto), [false, true]);
});

// two rows that the server keeps separate: same talk ID, other times
const conflitto = () => [
  prenotato({ ora_inizio: "09:00", ora_fine: "09:10" }),
  prenotato({ ora_inizio: "09:30", ora_fine: "09:40" }),
];

test("two rows with the same talk ID open and close independently", () => {
  const { card, ent } = nuovaScheda(conflitto());
  const chiamate = conChiamate(card);
  let righe = disegna(card, ent);
  assert.equal(righe.length, 2);
  righe[0].clic();
  righe[1].clic();
  assert.deepEqual(righe.map((r) => r.aperto), [true, true]);
  righe[1].clic();
  assert.deepEqual(disegna(card, ent).map((r) => r.aperto), [true, false]);
  assert.ok(chiamate.length > 0);
  assert.deepEqual([...new Set(chiamate.map((m) => m.talk_id))], ["1"]);
});

test("a new order of rows with the same talk ID keeps the open row", () => {
  const { card, ent } = nuovaScheda(conflitto());
  conChiamate(card);
  disegna(card, ent)[1].clic();
  ent.colloqui.attributes.items = conflitto().reverse();
  const html = (disegna(card, ent), card.shadowRoot.innerHTML);
  const aperte = [...html.matchAll(/aria-expanded="true">(.*?)<\/button>/gs)];
  assert.equal(aperte.length, 1);
  assert.match(aperte[0][1], /09:30–09:40/);
});

test("two equal rows with the same talk ID open one at a time", () => {
  const { card, ent } = nuovaScheda([prenotato(), prenotato()]);
  conChiamate(card);
  disegna(card, ent)[1].clic();
  assert.deepEqual(disegna(card, ent).map((r) => r.aperto), [false, true]);
});

test("one merged booking gives one booked row with its details next to a free slot", async () => {
  // the shape that the server sends after it merges the two portal sources
  const { card, ent } = nuovaScheda([
    prenotato({ id: "101", frame_id: "7", ora_fine: "09:10", aula: "Aula 4", ha_messaggi: true }),
    { data: giorno(1), ora_inizio: "09:10", ora_fine: "09:20", docente: "Docente A", stato: "disponibile" },
  ]);
  conChiamate(card, () => Promise.resolve(
    { link: "https://example.org/m", messages: [{ testo: "Testo", da: "docente" }] }));
  const righe = disegna(card, ent);
  const html = card.shadowRoot.innerHTML;
  assert.equal(righe.length, 1);
  assert.equal((html.match(/data-talk="101"/g) || []).length, 1);
  assert.equal((html.match(/data-apri-colloquio=/g) || []).length, 1);
  assert.match(html, /Aula 4/);
  righe[0].clic();
  await new Promise((r) => setImmediate(r));
  assert.equal(righe[0].link.figli.length, 2);
  assert.equal(righe[0].link.figli[0].href, "https://example.org/m");
});

test("a late link answer changes nothing after a context change", async () => {
  const { card, ent } = nuovaScheda([prenotato()]);
  let rispondi;
  conChiamate(card, () => new Promise((r) => { rispondi = r; }));
  const [riga] = disegna(card, ent);
  riga.clic();
  card._azzeraAperte();
  rispondi({ link: "https://example.org/m", messages: [{ testo: "x", da: "docente" }] });
  await new Promise((r) => setImmediate(r));
  assert.equal(riga.link.figli, undefined);
});

test("each Colloqui button and link only reads or opens a page", async () => {
  const { card, ent, finestra } = nuovaScheda([
    prenotato(),
    { data: giorno(2), ora_inizio: "09:00", docente: "Docente B", stato: "disponibile",
      link: "https://web.spaggiari.eu/p" },
  ]);
  const chiamate = [];
  const scritture = [];
  const aperture = [];
  card._hass = {
    states: {},
    callWS: (msg) => {
      chiamate.push(msg);
      return Promise.resolve({
        link: "https://example.org/m",
        messages: [{ testo: "https://example.org/a", da: "docente" }],
      });
    },
    callService: (...a) => scritture.push(a),
    callApi: (...a) => scritture.push(a),
    connection: { sendMessage: (m) => scritture.push(m), sendMessagePromise: (m) => scritture.push(m) },
  };
  card._entitaCard = "sensor.voti_test";
  finestra.open = (...a) => aperture.push(a);

  const figli = [];
  const link = { dataset: { talk: "1" }, appendChild: (n) => figli.push(n) };
  const dettagli = { hidden: true, querySelector: () => link };
  const bottone = (dataset) => ({
    dataset,
    parentElement: { querySelector: () => dettagli },
    setAttribute() {},
    addEventListener(tipo, funzione) { this[tipo] = funzione; },
  });
  let prenotati = [];
  let liberi = [];
  card.shadowRoot.querySelectorAll = (s) => {
    const html = card.shadowRoot.innerHTML;
    if (s === "[data-colloquio]")
      return (prenotati = [...html.matchAll(/data-chiave="([^"]*)" data-colloquio="([^"]*)"/g)]
        .map(([, chiave, colloquio]) => bottone({ chiave, colloquio })));
    if (s === "[data-apri-colloquio]")
      return (liberi = [...html.matchAll(/data-apri-colloquio="([^"]*)"/g)]
        .map(([, apriColloquio]) => bottone({ apriColloquio })));
    return [];
  };
  card._disegna(ent);
  // no other button is visible in the view
  assert.equal((card._vistaColloqui(ent).match(/<button/g) || []).length, prenotati.length + liberi.length);
  assert.equal(prenotati.length, 1);
  assert.equal(liberi.length, 1);
  assert.equal(chiamate.length, 0);

  // booked row: opens and closes the details, and only reads the meeting link
  prenotati[0].click();
  await new Promise((r) => setImmediate(r));
  prenotati[0].click();
  assert.deepEqual(chiamate.map((m) => m.type), ["cvv_dashboard/talk_link"]);
  assert.equal(aperture.length, 0);

  // free slot: only opens the official page
  liberi[0].click();
  assert.deepEqual(aperture, [["https://web.spaggiari.eu/p", "_blank", "noopener,noreferrer"]]);
  assert.equal(chiamate.length, 1);

  // meeting link and message link: plain links, a click sends nothing
  assert.equal(figli[0].href, "https://example.org/m");
  assert.equal(figli[0].ascoltatori, undefined);
  const nelMessaggio = figli[1].childNodes[2].childNodes.find((n) => n.href !== undefined);
  nelMessaggio.ascoltatori.click({ stopPropagation() {} });
  assert.equal(chiamate.length, 1);
  assert.deepEqual(scritture, []);
});
