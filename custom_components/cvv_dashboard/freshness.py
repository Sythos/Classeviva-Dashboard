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

"""Freshness of the data of one section, for the sensors and the card.

One rule for all sections:

    "ok"         the data comes from the current read
    "conservato" the current read failed: the data is from an earlier read
    "errore"     the current read failed or is incomplete, and no earlier data
                 replaces it. Rows of the current read can be present: they can
                 be incomplete. Without rows there is no usable data.

A section can also keep a more specific state without good data
("errore_dati", "non_disponibile").
"""
from __future__ import annotations

# states of a successful read; an empty list with one of them is good data
RIUSCITE = ("ok", "vuoto", "conservato")


def aggiornato(coordinator) -> bool:
    """False after a failed refresh: the coordinator keeps the old data.

    Reading a note or a notice sets last_update_success again, but not errore_a.
    """
    return (
        getattr(coordinator, "last_update_success", True)
        and getattr(coordinator, "errore_a", None) is None
    )


def stato_sezione(coordinator, stato: str | None, righe) -> str | None:
    """State of one section. `stato` is from the last completed refresh."""
    if aggiornato(coordinator):
        return stato
    if righe or stato in RIUSCITE:
        return "conservato"
    return stato if stato in ("errore_dati", "non_disponibile") else "errore"
