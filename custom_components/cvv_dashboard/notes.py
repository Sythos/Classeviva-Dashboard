# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# MIT License
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Identificazione delle singole annotazioni del portale.

Una nota si riconosce solo dai suoi identificatori (`evento_codice` e
`nota_id`), mai da nome, data o posizione della riga.
"""
from __future__ import annotations

import hashlib
import re

# Categorie accettate dalla rotta REST di lettura: annotazione, nota
# disciplinare, richiamo, sanzione.
TIPI_NOTA = ("NTTE", "NTCL", "NTWN", "NTST")

_RE_ID = re.compile(r"[0-9]{1,20}")


def identificabile(nota: dict) -> bool:
    """True se la riga porta tutto quello che serve per chiederne la lettura."""
    return (
        nota.get("evento_codice") in TIPI_NOTA
        and bool(_RE_ID.fullmatch(str(nota.get("nota_id") or "")))
        and bool(nota.get("host"))
    )


def chiave_nota(student_id: str | None, nota: dict) -> str:
    """Chiave opaca della nota, limitata a studente, server e anno; "" se non c'e'."""
    if not student_id or not identificabile(nota):
        return ""
    parti = (
        student_id, nota["host"], nota.get("anno_inizio"),
        nota["evento_codice"], nota["nota_id"],
    )
    return hashlib.sha256("|".join(str(p) for p in parti).encode()).hexdigest()[:32]


def trova(note: list[dict] | None, student_id: str | None, chiave: str) -> dict | None:
    """La nota con quella chiave, oppure None."""
    if not chiave:
        return None
    return next((n for n in note or [] if chiave_nota(student_id, n) == chiave), None)


def stessa_riga(note: list[dict], nota: dict) -> dict | None:
    """La riga di `note` con gli stessi identificatori di `nota`."""
    return next(
        (
            n for n in note
            if n.get("evento_codice") == nota.get("evento_codice")
            and n.get("nota_id") == nota.get("nota_id")
        ),
        None,
    )


def stato_nota(prima: list[dict], dopo: list[dict] | None, nota: dict) -> str:
    """Stato della nota in un elenco riletto: "non_letta", "letta" o "ignoto".

    "letta" richiede un elenco completo (non piu' corto del precedente) senza
    il pulsante di quella nota e senza pulsanti che non si sanno attribuire.
    """
    if not dopo:
        return "ignoto"
    non_lette = [n for n in dopo if not n.get("letta", True)]
    if stessa_riga(non_lette, nota) is not None:
        return "non_letta"
    if len(dopo) < len(prima) or any(
        not n.get("nota_id") or not n.get("evento_codice") for n in non_lette
    ):
        return "ignoto"
    return "letta"
