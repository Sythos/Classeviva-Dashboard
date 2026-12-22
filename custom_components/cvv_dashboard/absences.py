# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
"""Assenze, ritardi e uscite: normalizzazione e ordine, senza dipendenze di rete."""
from __future__ import annotations

import re
from datetime import date

# I codici sono quelli dei client pubblici e non sono confermati sul registro reale.
_TIPI = {"ABA0": "assenza", "ABR0": "ritardo", "ABU0": "uscita"}

# AAAAMMGG, oppure AAAA-MM-GG seguita al piu' da un orario
_DATA = re.compile(r"(\d{4})(\d{2})(\d{2})|(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?")

# numero di periodo oppure HH:MM; la card usa la stessa regola
_ORA = re.compile(r"([0-9]+)\s*(?::([0-5][0-9](?![0-9]))?.*)?")


def _data_iso(valore) -> str | None:
    """La data in forma AAAA-MM-GG, o None se manca o non esiste."""
    trovata = _DATA.fullmatch(valore) if isinstance(valore, str) else None
    if trovata is None:
        return None
    anno, mese, giorno = (parte for parte in trovata.groups() if parte)
    try:
        return date(int(anno), int(mese), int(giorno)).isoformat()
    except ValueError:
        return None


def _giustificata(valore) -> bool | None:
    """True o False solo per un booleano; ogni altro valore e' non confermato (None).

    Testi e numeri non hanno un significato noto: la truthiness non vale.
    """
    return valore if isinstance(valore, bool) else None


def _eventi(body):
    """L'elenco di eventi di una risposta, o None se la forma non e' supportata."""
    if isinstance(body, dict):
        eventi = body.get("events")
        if eventi is None:
            eventi = body.get("absences")
    else:
        eventi = body
    return eventi if isinstance(eventi, list) else None


def valido(body) -> bool:
    """True per un elenco vuoto o con almeno un evento leggibile."""
    eventi = _eventi(body)
    return eventi is not None and (not eventi or bool(normalizza(body)))


def normalizza(body) -> list[dict]:
    """Porta gli eventi a un elenco uniforme; scarta quelli senza una data valida."""
    eventi = _eventi(body)
    if eventi is None:
        return []
    out = []
    for e in eventi:
        if not isinstance(e, dict):
            continue
        data = _data_iso(e.get("evtDate"))
        if data is None:
            continue
        codice = str(e.get("evtCode") or "")
        ora = e.get("evtHPos")
        if ora in (None, ""):
            valore = e.get("evtValue")
            ora = valore if isinstance(valore, str) and ":" in valore else ""
        out.append(
            {
                "data": data,
                "ora": ora,
                "tipo": _TIPI.get(codice.upper(), "altro"),
                "giustificata": _giustificata(e.get("isJustified")),
                "motivo": str(e.get("justifReasonDesc") or ""),
                "codice": codice,
            }
        )
    return out


def ora_ordine(ora) -> tuple[int, int]:
    """Chiave (ora, minuti) di un evento; un numero di periodo vale (periodo, 0).

    Un valore vuoto o non numerico vale (0, 0).
    """
    trovata = _ORA.fullmatch(str(ora).strip())
    if trovata is None:
        return 0, 0
    return int(trovata[1]), int(trovata[2] or 0)


def ordina(voci: list[dict]) -> list[dict]:
    """Prima il piu' recente: per la stessa data, l'ora piu' alta."""
    return sorted(
        voci,
        key=lambda v: (str(v.get("data") or ""), ora_ordine(v.get("ora"))),
        reverse=True,
    )
