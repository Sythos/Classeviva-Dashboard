# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the read of one note, with made-up pages, identifiers and responses.
# The real code runs. Home Assistant and aiohttp are replaced by small stubs.
# Run: python -m unittest discover -s tests
import asyncio
import datetime
import importlib.util
import pathlib
import sys
import types
import unittest
from unittest import mock

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"
_PKG = "cvvnotes"


class _ClientError(Exception):
    pass


class _Coordinator:
    """Stands for DataUpdateCoordinator."""

    def __init__(self, hass, logger, **kwargs):
        self.hass = hass
        self.data = None
        self.pubblicazioni = 0

    def async_set_updated_data(self, data):
        self.data = data
        self.pubblicazioni += 1


class _CoordinatorEntity:
    def __init__(self, coordinator):
        self.coordinator = coordinator


def _modulo(nome, **attributi):
    modulo = types.ModuleType(nome)
    modulo.__dict__.update(attributi)
    return modulo


def _carica():
    dt = _modulo("homeassistant.util.dt", now=lambda: datetime.datetime(2026, 12, 11))
    stub = {
        "aiohttp": _modulo("aiohttp", ClientError=_ClientError, ClientSession=object),
        "homeassistant": _modulo("homeassistant"),
        "homeassistant.components": _modulo("homeassistant.components"),
        "homeassistant.components.sensor": _modulo(
            "homeassistant.components.sensor", SensorEntity=type("SensorEntity", (), {})
        ),
        "homeassistant.components.http": mock.MagicMock(),
        "homeassistant.components.http.auth": mock.MagicMock(),
        "homeassistant.core": _modulo("homeassistant.core", HomeAssistant=object),
        "homeassistant.exceptions": _modulo(
            "homeassistant.exceptions", ConfigEntryAuthFailed=type("Auth", (Exception,), {})
        ),
        "homeassistant.helpers": _modulo("homeassistant.helpers"),
        "homeassistant.helpers.aiohttp_client": _modulo(
            "homeassistant.helpers.aiohttp_client",
            async_create_clientsession=lambda hass: None,
            async_get_clientsession=lambda hass: None,
        ),
        "homeassistant.helpers.storage": _modulo(
            "homeassistant.helpers.storage", Store=lambda *a, **k: mock.AsyncMock()
        ),
        "homeassistant.helpers.update_coordinator": _modulo(
            "homeassistant.helpers.update_coordinator",
            DataUpdateCoordinator=_Coordinator,
            CoordinatorEntity=_CoordinatorEntity,
            UpdateFailed=type("UpdateFailed", (Exception,), {}),
        ),
        "homeassistant.util": _modulo("homeassistant.util", dt=dt),
        "homeassistant.util.dt": dt,
        _PKG: _modulo(_PKG),
        f"{_PKG}.download": _modulo(f"{_PKG}.download", DOWNLOAD_URL="/download"),
    }
    stub[_PKG].__path__ = [str(_DIR)]
    moduli = {}
    with mock.patch.dict(sys.modules, stub):
        for nome in ("const", "absences", "lessons", "talks", "homeworks", "notes",
                     "api", "web", "first_read", "coordinator", "sensor"):
            spec = importlib.util.spec_from_file_location(f"{_PKG}.{nome}", _DIR / f"{nome}.py")
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[f"{_PKG}.{nome}"] = modulo
            spec.loader.exec_module(modulo)
            moduli[nome] = modulo
    return moduli


_MODULI = _carica()
notes = _MODULI["notes"]
web = _MODULI["web"]
HOST = _MODULI["const"].BASE_HOST
STORICO = "web25.spaggiari.eu"


def _pagina(*righe):
    corpo = "".join(
        f"<tr><td>Docente</td><td>10-11-2026</td><td>{cella}</td><td>Annotazione</td></tr>"
        for cella in righe
    )
    return f'<table id="sort_table"><tbody>{corpo}</tbody></table>'


def _bottone(nota_id, codice="NTTE"):
    return f'<button class="btn leggi_nota" nota_id="{nota_id}" evento_codice="{codice}">Leggi</button>'


def _letta(nota_id, codice="NTTE"):
    return f'<span nota_id="{nota_id}" evento_codice="{codice}">testo dal portale</span>'


def _note(*righe, host=HOST, anno=2026):
    elenco = web.parse_note(_pagina(*righe))
    for nota in elenco:
        nota.update(host=host, anno_inizio=anno)
    return elenco


class _Risposta:
    def __init__(self, status=200, corpo=None, errore=None):
        self.status = status
        self._corpo = corpo
        self._errore = errore

    async def __aenter__(self):
        if self._errore:
            raise self._errore
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        if isinstance(self._corpo, Exception):
            raise self._corpo
        return self._corpo


class _Sessione:
    def __init__(self, risposta):
        self.risposta = risposta
        self.chiamate = []

    def post(self, url, **kwargs):
        self.chiamate.append((url, kwargs))
        return self.risposta


def _invia(risposta):
    sessione = _Sessione(risposta)
    client = web.CvvDashboardWebApi(sessione, "utente", "password")
    client._logged_in = True
    esito = asyncio.run(client.async_segna_nota_letta(HOST, "1", "NTTE", "55"))
    return esito, sessione, client


class RequestTests(unittest.TestCase):
    def test_one_post_on_the_rest_route_returns_the_text(self):
        esito, sessione, _ = _invia(_Risposta(corpo={"event": {"evtId": 55, "evtText": " testo "}}))
        self.assertEqual(esito, ("ok", "testo"))
        self.assertEqual(
            [u for u, _ in sessione.chiamate],
            [f"https://{HOST}/rest/w1/students/1/notes/NTTE/read/55"],
        )
        self.assertFalse(sessione.chiamate[0][1]["allow_redirects"])

    def test_a_rejection_is_not_repeated(self):
        for stato in (401, 404):
            esito, sessione, client = _invia(_Risposta(stato))
            self.assertEqual(esito, ("rifiutata", ""))
            self.assertEqual(len(sessione.chiamate), 1)
            self.assertEqual(client._logged_in, stato != 401)

    def test_timeout_errors_and_unknown_answers_are_uncertain(self):
        for risposta in (
            _Risposta(errore=TimeoutError()),
            _Risposta(errore=_ClientError()),
            _Risposta(500),
            _Risposta(302),
            _Risposta(corpo=ValueError()),
            _Risposta(corpo={"error": "x"}),
            _Risposta(corpo={"event": {"evtId": 99, "evtText": "altra nota"}}),
        ):
            with mock.patch.object(web.aiohttp, "ClientError", _ClientError):
                esito, sessione, _ = _invia(risposta)
            self.assertEqual(esito, ("incerta", ""))
            self.assertEqual(len(sessione.chiamate), 1)

    def test_an_answer_without_the_event_id_is_uncertain(self):
        for evento in ({}, {"evtText": "test"}, {"evtId": None, "evtText": "test"}):
            esito, sessione, _ = _invia(_Risposta(corpo={"event": evento}))
            self.assertEqual(esito, ("incerta", ""))
            self.assertEqual(len(sessione.chiamate), 1)

    def test_only_status_200_confirms_the_read(self):
        corpo = {"event": {"evtId": 55, "evtText": "test"}}
        for stato in (201, 302, 500, 503):
            esito, sessione, _ = _invia(_Risposta(stato, corpo=corpo))
            self.assertEqual(esito, ("incerta", ""))
            self.assertEqual(len(sessione.chiamate), 1)


class DiagnosticLogTests(unittest.TestCase):
    """The debug log shows what a check with a real account must confirm."""

    def _log(self, risposta):
        with self.assertLogs(web._LOGGER, level="DEBUG") as registro:
            esito = _invia(risposta)[0]
        return esito, "\n".join(registro.output)

    def test_the_log_shows_the_shape_without_values(self):
        corpo = {"event": {"evtId": 55, "evtText": "testo privato"}}
        esito, testo = self._log(_Risposta(corpo=corpo))
        self.assertEqual(esito, ("ok", "testo privato"))
        self.assertIn(f"server {HOST}, tipo NTTE, stato HTTP 200", testo)
        self.assertIn("campi di event evtId:int, evtText:str; evtId uguale", testo)
        for valore in ("testo privato", "55", "/students/"):
            self.assertNotIn(valore, testo)

    def test_the_log_shows_only_the_number_of_an_error(self):
        corpo = {"error": "130:CvvRestApi/invalid event-id 987654"}
        esito, testo = self._log(_Risposta(404, corpo=corpo))
        self.assertEqual(esito, ("rifiutata", ""))
        self.assertIn("codice di errore 130", testo)
        for valore in ("invalid", "987654"):
            self.assertNotIn(valore, testo)

    def test_a_response_that_is_not_json_keeps_the_result(self):
        for stato, atteso in ((200, "incerta"), (404, "rifiutata")):
            esito, testo = self._log(_Risposta(stato, corpo=ValueError()))
            self.assertEqual(esito, (atteso, ""))
            self.assertIn(f"stato HTTP {stato}, risposta non JSON", testo)


class KeyTests(unittest.TestCase):
    def test_parse_keeps_the_identifiers_of_an_unread_note(self):
        nota = _note(_bottone("55"))[0]
        self.assertFalse(nota["letta"])
        self.assertEqual((nota["nota_id"], nota["evento_codice"]), ("55", "NTTE"))

    def test_rows_with_the_same_name_and_date_have_different_keys(self):
        prima, seconda = _note(_bottone("55"), _bottone("56"))
        self.assertNotEqual(notes.chiave_nota("1", prima), notes.chiave_nota("1", seconda))

    def test_the_key_depends_on_the_student_the_server_and_the_year(self):
        nota = _note(_bottone("55"))[0]
        storica = _note(_bottone("55"), host=STORICO, anno=2025)[0]
        chiavi = {
            notes.chiave_nota("1", nota),
            notes.chiave_nota("2", nota),
            notes.chiave_nota("1", storica),
        }
        self.assertEqual(len(chiavi), 3)

    def test_a_note_that_cannot_be_identified_has_no_key(self):
        for cella in (_bottone(""), _bottone("5/../6"), _bottone("55", "ALTRO")):
            self.assertEqual(notes.chiave_nota("1", _note(cella)[0]), "")

    def test_only_the_exact_row_gives_the_state(self):
        nota = _note(_bottone("55"))[0]
        # the position of the row and the length of the list have no effect
        for dopo in (_note(_letta("55")), _note("altro testo", _letta("56"), _letta("55"))):
            self.assertEqual(notes.stato_nota(dopo, nota), "letta")
        for dopo in (_note(_bottone("55")), _note(_letta("56"), _bottone("55"))):
            self.assertEqual(notes.stato_nota(dopo, nota), "non_letta")

    def test_a_missing_or_conflicting_identity_is_unknown(self):
        nota = _note(_bottone("55"))[0]
        for dopo in (
            None,
            [],
            _note("testo", "altro testo"),
            _note("altro testo", _letta("56")),
            _note(_letta("55", codice="NTCL")),
            _note(_bottone("56"), "altro testo"),
            _note(_bottone(""), "altro testo"),
            _note(_letta("55"), _bottone("55")),
            _note(_letta("55"), _letta("55")),
        ):
            self.assertEqual(notes.stato_nota(dopo, nota), "ignoto")
        senza_id = _note(_bottone(""))[0]
        self.assertEqual(notes.stato_nota(_note("testo"), senza_id), "ignoto")


class _Web:
    """Portal stub: each passive read takes the next list."""

    def __init__(self, elenchi, risposta=("ok", "testo completo")):
        self.elenchi = list(elenchi)
        self.piani = []
        self.risposta = risposta
        self.async_segna_nota_letta = mock.AsyncMock(side_effect=self._segna)

    async def _segna(self, *args):
        await asyncio.sleep(0)
        return self.risposta

    async def async_fetch_note(self, piani):
        self.piani.append(piani)
        elenco = self.elenchi.pop(0)
        if isinstance(elenco, Exception):
            raise elenco
        return {"note": elenco}


def _coordinatore(portale, note):
    c = _MODULI["coordinator"].CvvDashboardCoordinator(
        types.SimpleNamespace(data={}), "utente", "password"
    )
    c.api.student_id = "1"
    c.web = portale
    c.data = {"note_web": note}
    return c


def _leggi(c, indice=0):
    chiave = notes.chiave_nota("1", c.data["note_web"][indice])
    return asyncio.run(c.async_leggi_nota(chiave))


def _attributi(c, **opzioni):
    return _MODULI["sensor"].NotesSensor(c, "entry")._attributes(**opzioni)


class CoordinatorTests(unittest.TestCase):
    def test_success_reads_only_the_selected_note_and_updates_the_counts(self):
        note = _note(_bottone("55"), _bottone("56"))
        portale = _Web([_note(_bottone("55"), _bottone("56"))])
        c = _coordinatore(portale, note)
        self.assertEqual(_attributi(c)["da_leggere"], 2)
        self.assertEqual(_leggi(c), {"esito": "letta", "testo": "testo completo"})
        portale.async_segna_nota_letta.assert_awaited_once_with(HOST, "1", "NTTE", "55")
        self.assertEqual(_attributi(c)["da_leggere"], 1)
        self.assertEqual(c.pubblicazioni, 1)

    def test_a_historical_note_uses_its_server_and_year(self):
        portale = _Web([_note(_bottone("55"), host=STORICO, anno=2025)])
        c = _coordinatore(portale, _note(_bottone("55"), host=STORICO, anno=2025))
        _leggi(c)
        self.assertEqual(portale.piani, [[(STORICO, 2025, True)]])
        self.assertEqual(portale.async_segna_nota_letta.await_args.args[0], STORICO)

    def test_an_unknown_key_sends_nothing(self):
        portale = _Web([])
        c = _coordinatore(portale, _note(_bottone("55")))
        self.assertEqual(asyncio.run(c.async_leggi_nota("x" * 32))["esito"], "non_trovata")
        portale.async_segna_nota_letta.assert_not_awaited()

    def test_a_failed_check_sends_nothing(self):
        portale = _Web([_ClientError()])
        c = _coordinatore(portale, _note(_bottone("55")))
        self.assertEqual(_leggi(c)["esito"], "errore")
        portale.async_segna_nota_letta.assert_not_awaited()
        self.assertFalse(c.data["note_web"][0]["letta"])

    def test_a_rejection_does_not_change_the_local_state(self):
        portale = _Web([_note(_bottone("55"))], ("rifiutata", ""))
        c = _coordinatore(portale, _note(_bottone("55")))
        self.assertEqual(_leggi(c)["esito"], "errore")
        self.assertFalse(c.data["note_web"][0]["letta"])
        self.assertEqual(c.pubblicazioni, 0)

    def test_an_uncertain_result_is_checked_before_a_new_request(self):
        non_letta = _note(_bottone("55"))
        portale = _Web(
            [non_letta, _ClientError(), _note(_letta("55"))], ("incerta", "")
        )
        c = _coordinatore(portale, _note(_bottone("55")))
        chiave = notes.chiave_nota("1", c.data["note_web"][0])
        self.assertEqual(_leggi(c)["esito"], "incerta")
        self.assertFalse(c.data["note_web"][0]["letta"])
        secondo = asyncio.run(c.async_leggi_nota(chiave))
        self.assertEqual(secondo["esito"], "letta")
        portale.async_segna_nota_letta.assert_awaited_once()
        self.assertEqual(_attributi(c)["da_leggere"], 0)

    def test_a_confirmed_read_without_text_reads_the_list_again(self):
        dopo = _note(_letta("55"))
        portale = _Web([_note(_bottone("55")), dopo], ("ok", ""))
        c = _coordinatore(portale, _note(_bottone("55")))
        self.assertEqual(_leggi(c), {"esito": "letta", "testo": "testo dal portale"})

    def test_a_confirmed_read_stays_read_if_the_new_list_fails(self):
        portale = _Web([_note(_bottone("55")), _ClientError()], ("ok", ""))
        c = _coordinatore(portale, _note(_bottone("55")))
        self.assertEqual(_leggi(c), {"esito": "letta", "testo": ""})
        self.assertTrue(c.data["note_web"][0]["letta"])

    def test_a_read_without_text_stays_unread_if_the_new_list_says_unread(self):
        portale = _Web([_note(_bottone("55")), _note(_bottone("55"))], ("ok", ""))
        c = _coordinatore(portale, _note(_bottone("55")))
        self.assertEqual(_leggi(c), {"esito": "incerta", "testo": ""})
        self.assertFalse(c.data["note_web"][0]["letta"])
        self.assertEqual(_attributi(c)["da_leggere"], 1)
        self.assertEqual(c.pubblicazioni, 0)
        portale.async_segna_nota_letta.assert_awaited_once()

    def test_a_different_note_does_not_confirm_the_target(self):
        # same length, the target is gone and a note with another ID is there
        dopo = _note("testo", _letta("57"))
        portale = _Web([dopo])
        c = _coordinatore(portale, _note(_bottone("55"), "testo"))
        self.assertEqual(_leggi(c), {"esito": "incerta", "testo": ""})
        portale.async_segna_nota_letta.assert_not_awaited()
        self.assertFalse(c.data["note_web"][0]["letta"])
        self.assertEqual(c.pubblicazioni, 0)

    def test_a_removed_id_after_an_uncertain_request_stays_uncertain(self):
        senza_id = _note("testo dal portale")
        portale = _Web([_note(_bottone("55")), senza_id, senza_id], ("incerta", ""))
        c = _coordinatore(portale, _note(_bottone("55")))
        for _ in range(2):
            self.assertEqual(_leggi(c), {"esito": "incerta", "testo": ""})
        portale.async_segna_nota_letta.assert_awaited_once()
        self.assertFalse(c.data["note_web"][0]["letta"])
        self.assertEqual(c.pubblicazioni, 0)

    def test_a_repeated_request_after_a_confirmed_read_sends_nothing(self):
        for risposta, elenchi in (
            (("ok", "testo completo"), [_note(_bottone("55"))]),
            (("incerta", ""), [_note(_bottone("55")), _note(_letta("55"))]),
        ):
            portale = _Web(elenchi, risposta)
            c = _coordinatore(portale, _note(_bottone("55")))
            chiave = notes.chiave_nota("1", c.data["note_web"][0])
            primo = asyncio.run(c.async_leggi_nota(chiave))
            letture = len(portale.piani)
            self.assertEqual(asyncio.run(c.async_leggi_nota(chiave)), primo)
            self.assertEqual(primo["esito"], "letta")
            self.assertEqual(len(portale.piani), letture)
            portale.async_segna_nota_letta.assert_awaited_once()

    def test_two_clicks_at_the_same_time_send_one_request(self):
        portale = _Web([_note(_bottone("55"))])
        c = _coordinatore(portale, _note(_bottone("55")))
        chiave = notes.chiave_nota("1", c.data["note_web"][0])

        async def doppio():
            return await asyncio.gather(c.async_leggi_nota(chiave), c.async_leggi_nota(chiave))

        self.assertEqual([r["esito"] for r in asyncio.run(doppio())], ["letta", "letta"])
        portale.async_segna_nota_letta.assert_awaited_once()

    def test_the_attributes_keep_the_text_limit(self):
        lungo = "a" * 1000
        portale = _Web([_note(_bottone("55"))], ("ok", lungo))
        c = _coordinatore(portale, _note(_bottone("55")))
        self.assertEqual(_leggi(c)["testo"], lungo)
        voce = _attributi(c)["items"][0]
        self.assertEqual(len(voce["testo"]), _MODULI["sensor"].NOTE_TESTO_MAX)
        self.assertNotIn("nota_id", voce)
        self.assertNotIn("host", voce)
        self.assertIn("chiave", voce)

    def test_only_an_identifiable_unread_note_has_a_key_in_the_sensor(self):
        c = _coordinatore(_Web([]), _note(_bottone("55"), _bottone(""), "testo"))
        self.assertEqual(sum("chiave" in v for v in _attributi(c)["items"]), 1)


if __name__ == "__main__":
    unittest.main()
