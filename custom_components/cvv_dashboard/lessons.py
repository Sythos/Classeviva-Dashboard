# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
"""Lezioni (argomenti svolti): normalizzazione e ordine, senza dipendenze di rete."""
from __future__ import annotations

import re
from datetime import date, timedelta

# Giorni letti all'indietro, oggi compreso: l'ultima settimana.
GIORNI_INDIETRO = 6

# Le sole forme di data ammesse: ISO e compatta.
_RE_DATA = re.compile(r"([0-9]{4})(-?)([0-9]{2})\2([0-9]{2})")

# numero di periodo oppure HH:MM; la card usa la stessa regola
_ORA = re.compile(r"([0-9]+)\s*(?::([0-5][0-9](?![0-9]))?.*)?")


def intervallo(oggi: date) -> tuple[date, date]:
    """Primo e ultimo giorno letti: gli ultimi 6 giorni e oggi."""
    return oggi - timedelta(days=GIORNI_INDIETRO), oggi


def _data_iso(valore) -> str | None:
    """"AAAA-MM-GG" per una data reale in forma ISO o compatta, altrimenti None."""
    trovata = _RE_DATA.fullmatch(valore) if isinstance(valore, str) else None
    if not trovata:
        return None
    anno, _, mese, giorno = trovata.groups()
    try:
        return date(int(anno), int(mese), int(giorno)).isoformat()
    except ValueError:
        return None


def _testo(valore) -> str:
    return " ".join(str(valore or "").split())


def _elenco(body):
    """L'elenco di lezioni di una risposta, o None se la forma non e' supportata."""
    lezioni = body.get("lessons") if isinstance(body, dict) else body
    return lezioni if isinstance(lezioni, list) else None


def _riga_valida(voce) -> bool:
    """True se la riga e' usabile: data reale e campi leggibili.

    I campi diversi dalla data possono essere assenti o null.
    """
    if not isinstance(voce, dict) or _data_iso(voce.get("evtDate")) is None:
        return False
    testi = ("subjectDesc", "lessonType", "authorName", "lessonArg")
    if any(not isinstance(voce.get(k), (str, type(None))) for k in testi):
        return False
    return all(
        isinstance(voce.get(k), (int, str, type(None))) for k in ("evtHPos", "evtDuration")
    )


def valido(body) -> bool:
    """True per un elenco vuoto, o con almeno una riga usabile."""
    lezioni = _elenco(body)
    return lezioni is not None and (not lezioni or any(map(_riga_valida, lezioni)))


def normalizza(body) -> list[dict]:
    """Porta le righe usabili a un elenco uniforme e scarta le altre."""
    lezioni = _elenco(body)
    if lezioni is None:
        return []
    out = []
    for e in lezioni:
        if not _riga_valida(e):
            continue
        ora = e.get("evtHPos")
        durata = e.get("evtDuration")
        out.append(
            {
                "data": _data_iso(e.get("evtDate")),
                "ora": ora if isinstance(ora, int) else _testo(ora),
                "durata": durata if isinstance(durata, int) else _testo(durata),
                "materia": _testo(e.get("subjectDesc")),
                "tipo": _testo(e.get("lessonType")),
                "docente": _testo(e.get("authorName")),
                "argomento": _testo(e.get("lessonArg")),
            }
        )
    return out


def ora_ordine(ora) -> tuple[int, int]:
    """Chiave (ora, minuti) di una lezione; un numero di periodo vale (periodo, 0).

    Un valore vuoto o non numerico vale (0, 0).
    """
    trovata = _ORA.fullmatch(str(ora).strip())
    if trovata is None:
        return 0, 0
    return int(trovata[1]), int(trovata[2] or 0)


def ordina(voci: list[dict]) -> list[dict]:
    """Prima la piu' recente: per la stessa data, l'ora piu' alta."""
    return sorted(
        voci,
        key=lambda v: (str(v.get("data") or ""), ora_ordine(v.get("ora"))),
        reverse=True,
    )
