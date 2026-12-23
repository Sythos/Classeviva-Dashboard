// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Sythos <sythos@gmail.com>
// Author: Sythos <sythos@gmail.com>
//
// Tests of the read button of a note, with made-up data. Run: node --test tests/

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

function nuovaScheda(callWS) {
  const definiti = new Map();
  class Elemento {
    attachShadow() {
      this.shadowRoot = { innerHTML: "", querySelector: () => null, querySelectorAll: () => [] };
      return this.shadowRoot;
    }
    addEventListener() {}
    setAttribute() {}
    getAttribute() {}
  }
  const contesto = {
    HTMLElement: Elemento,
    customElements: { get: (n) => definiti.get(n), define: (n, c) => definiti.set(n, c) },
    window: { customCards: [] },
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    document: { createElement: () => new Elemento() },
    console: { info() {}, error() {}, warn() {}, log() {} },
    URL,
  };
  vm.createContext(contesto);
  vm.runInContext(`(function () {\n${CODICE}\n})();`, contesto, { filename: FILE });
  const card = new (definiti.get("cvv-dashboard-card"))();
  card.setConfig({ vista: "note" });
  const chiamate = [];
  card._hass = { states: {}, callWS: (m) => { chiamate.push({ ...m }); return callWS(m); } };
  card._entitaCard = "sensor.voti_test";
  const ent = {
    note: {
      state: "2",
      attributes: {
        da_leggere: 2,
        items: [
          { data: "2026-11-10", categoria: "annotazione", letta: false, chiave: "abc", testo: "" },
          { data: "2026-11-10", categoria: "annotazione", letta: false, testo: "" },
        ],
      },
    },
  };
  card._datiEntita = ent;
  return { card, ent, chiamate };
}

const bottoni = (html) => html.match(/<button[^>]*leggi-nota[^>]*>/g) || [];

test("only an identifiable unread note has a button, with a visible notice", () => {
  const { card, ent, chiamate } = nuovaScheda(() => Promise.resolve({}));
  const html = card._vistaNote(ent);
  assert.equal(bottoni(html).length, 1);
  assert.match(bottoni(html)[0], /data-nota="abc"/);
  assert.match(bottoni(html)[0], /aria-describedby="avviso-nota-0"/);
  assert.match(html, /registra la presa visione/);
  assert.equal(chiamate.length, 0);
});

test("a failed read is not shown as an empty list", () => {
  const { card } = nuovaScheda(() => Promise.resolve({}));
  const vista = (stato_dati) => card._vistaNote({ note: { attributes: { items: [], stato_dati } } });
  const scrutini = (stato_dati, items = []) =>
    card._vistaScrutini({ scrutini: { attributes: { items, stato_dati } } });
  assert.match(scrutini("errore"), /Scrutini non disponibili/);
  assert.match(scrutini("ok"), /Nessun documento di scrutinio/);
  assert.match(scrutini("errore", [{ descrizione: "Pagella" }]), /Aggiornamento non riuscito/);
  assert.doesNotMatch(scrutini("ok", [{ descrizione: "Pagella" }]), /Aggiornamento non riuscito/);
  const righe = { items: [{ categoria: "annotazione", testo: "x", letta: true }], stato_dati: "errore" };
  assert.match(card._vistaNote({ note: { attributes: righe } }), /Aggiornamento non riuscito/);
  assert.match(vista("errore"), /Annotazioni non disponibili/);
  assert.match(vista("ok"), /Nessuna nota/);
});

test("a click sends one request and shows the text as text", async () => {
  let rispondi;
  const { card, ent, chiamate } = nuovaScheda(() => new Promise((r) => { rispondi = r; }));
  const prima = card._leggiNota("abc", ent);
  assert.match(bottoni(card._vistaNote(ent))[0], /disabled/);
  await card._leggiNota("abc", ent);
  rispondi({ esito: "letta", testo: "<img src=x onerror=alert(1)>" });
  await prima;
  assert.deepEqual(chiamate, [
    { type: "cvv_dashboard/read_note", entity_id: "sensor.voti_test", note_key: "abc" },
  ]);
  const html = card._vistaNote(ent);
  assert.equal(bottoni(html).length, 0);
  assert.match(html, /&lt;img/);
  assert.doesNotMatch(html, /<img/);
  assert.match(card._contatore("note", ent), />1</);
});

test("an error keeps the note unread and allows a new click", async () => {
  const { card, ent } = nuovaScheda(() => Promise.resolve({ esito: "errore", testo: "" }));
  await card._leggiNota("abc", ent);
  const html = card._vistaNote(ent);
  assert.doesNotMatch(bottoni(html)[0], /disabled/);
  assert.match(html, /Lettura non riuscita/);
  assert.match(card._contatore("note", ent), />2</);
});

test("a lost connection shows an uncertain result and sends no second request", async () => {
  const { card, ent, chiamate } = nuovaScheda(() => Promise.reject(new Error("timeout")));
  await card._leggiNota("abc", ent);
  assert.match(card._vistaNote(ent), /Esito incerto/);
  assert.equal(chiamate.length, 1);
});

test("the request carries the selected year", async () => {
  const { card, ent, chiamate } = nuovaScheda(() => Promise.resolve({ esito: "letta", testo: "t" }));
  card._annoLink = 2025;
  await card._leggiNota("abc", ent);
  assert.equal(chiamate[0].anno, 2025);
});

test("a late note answer does not draw the data of another context", async () => {
  let rispondi;
  const { card, ent } = nuovaScheda(() => new Promise((r) => { rispondi = r; }));
  let disegni = 0;
  card._disegna = () => { disegni += 1; };
  const lettura = card._leggiNota("abc", ent);
  card._datiEntita = { note: { attributes: { items: [{ chiave: "def", letta: false }] } } };
  rispondi({ esito: "letta", testo: "t" });
  await lettura;
  assert.equal(disegni, 1);
});
