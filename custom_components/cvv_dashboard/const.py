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

"""Costanti per l'integrazione CVV Dashboard."""

DOMAIN = "cvv_dashboard"

CONF_USERNAME = "Username"
CONF_PASSWORD = "Password"
CONF_ANNO = "Anno"
CONF_SERVER = "Server"
# Opzione della config entry: mostra la dashboard nel menu laterale.
CONF_SIDEBAR = "Sidebar"

# School scale of a numeric grade, for web grades and REST grades.
VOTO_MINIMO = 0
VOTO_MASSIMO = 10


def voto_in_scala(numero: float) -> float | None:
    """The number if it is on the school scale, or None.

    NaN and infinity are not on the scale.
    """
    return numero if VOTO_MINIMO <= numero <= VOTO_MASSIMO else None


# Valore che significa "usa l'anno piu' recente che l'account puo' vedere".
ANNO_ULTIMO = "Ultimo"

# Header estratti dall'app ufficiale Android (mitmproxy, ago 2026).
# ATTENZIONE: la chiave è "Tg1NWEwNGIgIC0K" e lo User-Agent "cvvs/5.12.02/android".
# Questi vengono cambiati periodicamente da Spaggiari: se il login inizia a dare
# errore "apikey.3" vanno ri-catturati da una nuova versione dell'app.
API_KEY = "Tg1NWEwNGIgIC0K"
USER_AGENT = "cvvs/5.12.02/android"

BASE_HOST = "web.spaggiari.eu"
# Server che si possono scegliere nella configurazione. Il primo e' il predefinito.
# L'elenco e' chiuso: utente e password non vanno mai a un indirizzo scritto a mano.
SERVERS = (BASE_HOST, "web.spaggiari.sm")


def suffisso_server(server: str) -> str:
    """Marker of the portal server in the identity keys.

    The default server has no marker: its saved keys do not change.
    """
    return "" if server == BASE_HOST else f"_{server.rsplit('.', 1)[-1]}"


def radice_unica(student_id, anno: int | None, server: str) -> str:
    """Root of the unique_id: student, fixed year and portal server."""
    radice = f"{student_id}_{anno}" if anno is not None else str(student_id)
    return radice + suffisso_server(server)

# Il portale WEB legacy (voti) rifiuta gli header dell'app: serve un UA da browser.
WEB_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:154.0) Gecko/20100101 Firefox/154.0"
)

# Ogni quanto aggiornare i dati (i token durano 90 minuti, quindi 30 è comodo).
UPDATE_MINUTES = 30
# Secondi di pausa dopo un aggiornamento fallito di un anno caricato su richiesta.
ATTESA_DOPO_ERRORE = 300
# Secondi di soli 422 al login prima di chiedere di nuovo la password.
TOLLERANZA_422 = 3 * 60 * 60
# Secondi minimi tra due login dopo un 422: poco meno di UPDATE_MINUTES, cosi'
# gli aggiornamenti periodici passano e i tentativi ravvicinati di avvio no.
PAUSA_422 = 25 * 60
# Testo fisso mostrato all'utente quando la pausa blocca un login.
TESTO_LOGIN_IN_PAUSA = "Accesso in pausa dopo un errore 422. Riprova piu' tardi."
