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
