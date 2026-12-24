// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Sythos <sythos@gmail.com>
// Author: Sythos <sythos@gmail.com>
//
// Tests of the old-data label of each card view. They use made-up data only.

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

function nuovaScheda() {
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
  card.setConfig({});
  return card;
}

const VECCHI = /non essere aggiornati/;

// view -> [section, render, text of a confirmed empty list]
const VISTE = {
  bacheca: ["bacheca", (c, e) => c._vistaBacheca(e), /Nessuna comunicazione/],
  note: ["note", (c, e) => c._vistaNote(e), /Nessuna nota/],
  scrutini: ["scrutini", (c, e) => c._vistaScrutini(e), /Nessun documento/],
  assenze: ["assenze", (c, e) => c._vistaAssenze(e), /Nessuna assenza/],
  colloqui: ["colloqui", (c, e) => c._vistaColloqui(e), /Nessun colloquio/],
  agenda: ["agenda", (c, e) => c._vistaAgenda(e), /Nessun evento/],
  compiti: ["compiti", (c, e) => c._vistaAgenda(e, true), /Nessun compito/],
};

for (const [nome, [sezione, disegna, vuoto]] of Object.entries(VISTE)) {
  const vista = (stato) =>
    disegna(nuovaScheda(), {
      [sezione]: { state: "0", attributes: { items: [], stato_dati: stato } },
    });

  test(`${nome}: a kept empty list has the old-data label`, () => {
    const html = vista("conservato");
    assert.match(html, VECCHI);
    assert.match(html, vuoto);
  });

  test(`${nome}: a failed read without data is not an empty list`, () => {
    assert.doesNotMatch(vista("errore"), vuoto);
  });

  test(`${nome}: a good read has no old-data label`, () => {
    assert.doesNotMatch(vista("ok"), VECCHI);
  });
}

const INCOMPLETI = /possono essere incompleti/;

for (const nome of ["agenda", "compiti"]) {
  const [sezione, disegna] = VISTE[nome];
  const vista = (stato_dati, inizio) => disegna(nuovaScheda(), {
    [sezione]: {
      state: "1",
      attributes: { items: [{ inizio, tipo: "Compiti", note: "Riga" }], stato_dati },
    },
  });

  test(`${nome}: current rows of an incomplete read have the incomplete label`, () => {
    const html = vista("errore", "2099-01-01T08:00:00");
    assert.match(html, INCOMPLETI);
    assert.match(html, /Riga/);
    assert.doesNotMatch(html, VECCHI);
  });

  test(`${nome}: an incomplete read with only past rows keeps the label`, () => {
    const html = vista("errore", "2000-01-01T08:00:00");
    assert.match(html, INCOMPLETI);
    assert.match(html, /nei dati letti/);
    assert.doesNotMatch(html, NON_DISPONIBILE);
  });

  test(`${nome}: kept rows have the old-data label`, () => {
    const html = vista("conservato", "2099-01-01T08:00:00");
    assert.match(html, VECCHI);
    assert.match(html, /Riga/);
    assert.doesNotMatch(html, INCOMPLETI);
  });

  test(`${nome}: a failed read without rows has no usable data`, () => {
    const html = disegna(nuovaScheda(), {
      [sezione]: { state: "0", attributes: { items: [], stato_dati: "errore" } },
    });
    assert.match(html, NON_DISPONIBILE);
    assert.doesNotMatch(html, INCOMPLETI);
  });
}

test("talks: kept rows have the old-data label and the cause", () => {
  const card = nuovaScheda();
  const items = [{ data: "2026-12-24", ora_inizio: "09:00", docente: "A", stato: "disponibile" }];
  const html = card._vistaColloqui({
    colloqui: { state: "0", attributes: { items, stato_dati: "conservato", causa: "errore_dati" } },
  });
  assert.match(html, /Non aggiornato/);
  assert.match(html, /non è riconosciuta/);
  assert.doesNotMatch(html, />Disponibile</);
});

// Attributes that an unavailable sensor can keep from an earlier state.
const VECCHI_ATTRIBUTI = [{}, ...["ok", "conservato", "errore"].map((stato_dati) => ({ items: [], stato_dati }))];
const NON_DISPONIBILE = /non disponibil/;

for (const [nome, [sezione, disegna, vuoto]] of Object.entries(VISTE)) {
  const vista = (entita) => disegna(nuovaScheda(), entita ? { [sezione]: entita } : {});

  test(`${nome}: an unavailable sensor is not an empty list`, () => {
    for (const attributes of VECCHI_ATTRIBUTI) {
      const html = vista({ state: "unavailable", attributes });
      assert.match(html, NON_DISPONIBILE);
      assert.doesNotMatch(html, vuoto);
    }
  });

  test(`${nome}: a missing sensor is not an empty list`, () => {
    const html = vista(undefined);
    assert.match(html, NON_DISPONIBILE);
    assert.doesNotMatch(html, vuoto);
  });

  test(`${nome}: a zero count with an empty list is a valid result`, () => {
    // without its own list, the Compiti view reads the Agenda sensor
    for (const attributes of nome === "compiti" ? [{ items: [] }] : [{}, { items: [] }]) {
      const html = vista({ state: "0", attributes });
      assert.match(html, vuoto);
      assert.doesNotMatch(html, NON_DISPONIBILE);
    }
  });
}

test("an unavailable sensor keeps the specific states of the talks", () => {
  const vista = (stato_dati) => nuovaScheda()._vistaColloqui({
    colloqui: { state: "unavailable", attributes: { items: [], stato_dati } },
  });
  assert.match(vista("non_disponibile"), /Funzione non disponibile per questo account/);
  assert.match(vista("errore_dati"), /non è riconosciuta/);
});

test("an unavailable sensor marks the rows of its old attributes", () => {
  const casi = [
    ["_vistaBacheca", "bacheca", { pub_id: "1", titolo: "T", letto: true, testo: "x" }],
    ["_vistaNote", "note", { categoria: "annotazione", testo: "x", letta: true }],
    ["_vistaScrutini", "scrutini", { descrizione: "x" }],
    ["_vistaAssenze", "assenze", { data: "2026-10-01", tipo: "assenza" }],
  ];
  for (const [metodo, sezione, riga] of casi) {
    const html = nuovaScheda()[metodo]({
      [sezione]: { state: "unavailable", attributes: { items: [riga] } },
    });
    assert.match(html, VECCHI, metodo);
  }
  const colloquio = { data: "2026-12-24", docente: "A", stato: "disponibile" };
  const html = nuovaScheda()._vistaColloqui({
    colloqui: { state: "unavailable", attributes: { items: [colloquio] } },
  });
  assert.match(html, /Non aggiornato/);
});

// view -> [render, needed sensors, text of a confirmed empty view]
const VISTE_VOTI = {
  medie: ["_vistaMedie", ["media"], /Nessuna media/],
  voti: ["_vistaVoti", ["voti", "media"], /Nessun voto/],
};

for (const [nome, [metodo, necessari, vuoto]] of Object.entries(VISTE_VOTI)) {
  const buoni = () => ({
    voti: { state: "0", attributes: { items: [] } },
    media: { state: "unknown", attributes: {} },
  });

  test(`${nome}: good sensors without grades give the empty view`, () => {
    assert.match(nuovaScheda()[metodo](buoni()), vuoto);
  });

  test(`${nome}: a missing or unavailable sensor is not an empty view`, () => {
    for (const chiave of necessari) {
      for (const entita of [undefined, { state: "unavailable", attributes: {} },
        { state: "unavailable", attributes: { items: [], stato_dati: "ok" } }]) {
        const html = nuovaScheda()[metodo]({ ...buoni(), [chiave]: entita });
        assert.match(html, /Voti non disponibili/, chiave);
        assert.doesNotMatch(html, vuoto, chiave);
      }
    }
  });
}

const TESTO_CONSERVATO = "Dati provenienti dalla memoria, potrebbero non essere aggiornati " +
  "per indisponibilità del sito ClasseViva";
const INFO = `<div class="info-dati" role="status">${TESTO_CONSERVATO}</div>`;
const STILE_AVVISO = /class="avviso(-dati|-colloqui)?"/;

const RIGHE = {
  bacheca: { pub_id: "1", titolo: "Riga", letto: true, testo: "x" },
  note: { categoria: "annotazione", testo: "Riga", letta: true },
  scrutini: { descrizione: "Riga" },
  assenze: { data: "2026-10-01", tipo: "Riga", giustificata: true },
  colloqui: { data: "2099-01-01", docente: "Riga", stato: "disponibile" },
  agenda: { inizio: "2099-01-01T08:00:00", tipo: "Compiti", note: "Riga" },
  compiti: { inizio: "2099-01-01T08:00:00", tipo: "Compiti", note: "Riga" },
};

// the direct sensors and the WebSocket answer give the same entity shape to the views
for (const [nome, [sezione, disegna]] of Object.entries(VISTE)) {
  const vista = (stato_dati, state = "1") => disegna(nuovaScheda(), {
    [sezione]: { state, attributes: { items: [RIGHE[nome]], stato_dati } },
  });

  test(`${nome}: retained rows stay with the neutral message only`, () => {
    const html = vista("conservato");
    assert.ok(html.includes(INFO));
    assert.doesNotMatch(html, STILE_AVVISO);
    // the absence row has no free text: check its element
    assert.match(html, nome === "assenze" ? /class="assenza / : /Riga/);
  });

  test(`${nome}: a failed read has the warning style and not the neutral message`, () => {
    const html = vista("errore");
    assert.match(html, STILE_AVVISO);
    assert.ok(!html.includes(TESTO_CONSERVATO));
  });

  test(`${nome}: a good read has no freshness message`, () => {
    const html = vista("ok");
    assert.doesNotMatch(html, STILE_AVVISO);
    assert.doesNotMatch(html, /info-dati/);
  });

  test(`${nome}: an unavailable sensor has the warning, also after retained data`, () => {
    const html = vista("conservato", "unavailable");
    assert.match(html, STILE_AVVISO);
    assert.ok(!html.includes(TESTO_CONSERVATO));
  });
}

for (const [nome, [metodo]] of Object.entries(VISTE_VOTI)) {
  const items = [{ materia: "Riga", voto: "8", valore: 8, data: "2026-10-05" }];
  const per_materia = [{ materia: "Riga", media: 8, voti: 1, insufficienze: 0 }];
  const vista = (stato_dati, state = "8") => nuovaScheda()[metodo]({
    voti: { state: "1", attributes: { items, stato_dati } },
    media: { state, attributes: { per_materia, stato_dati } },
  });

  test(`${nome}: each grade state has its own message and style`, () => {
    assert.ok(vista("conservato").includes(INFO));
    assert.match(vista("conservato"), /class="cerchio"|Riga/);
    assert.doesNotMatch(vista("conservato"), STILE_AVVISO);
    assert.match(vista("errore"), STILE_AVVISO);
    assert.match(vista("conservato", "unavailable"), STILE_AVVISO);
    assert.doesNotMatch(vista("ok"), /info-dati|avviso-dati/);
  });
}

test("the neutral message uses the text colour of the theme", () => {
  assert.match(CODICE, /\.info-dati \{ color: var\(--primary-text-color\); padding: 6px 0; \}/);
});
