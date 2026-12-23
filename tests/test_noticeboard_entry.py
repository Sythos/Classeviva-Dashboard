# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the noticeboard read service with two mocked entries.
# Run: python -m unittest discover -s tests
import asyncio
import pathlib
import textwrap
import unittest
from types import SimpleNamespace
from unittest import mock

from test_noticeboard import BASE_HOST, _client, _Risposta, _Sessione, api
from test_year import _MODULI

_BASE = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"


class HomeAssistantError(Exception):
    pass


class FakeApi:
    def __init__(self, testo):
        self.testo = testo
        self.chiamate = []

    async def leggi_comunicazione(self, codice, pub_id):
        self.chiamate.append((codice, pub_id))
        return self.testo

    def ricorda_testo(self, voce, testo):
        pass


class FakeCoordinator:
    def __init__(self, testo, letto=False, pub_id="100", data="2026-10-01"):
        self.api = FakeApi(testo)
        self.data = {"noticeboard": [
            {"pubId": pub_id, "evtCode": "CF", "readStatus": letto, "cntTitle": "T", "text": "",
             "pubDT": data}
        ]}
        self.aggiornamenti = 0
        self.blocco_dati = asyncio.Lock()

    def async_set_updated_data(self, data):
        self.aggiornamenti += 1

    async def async_con_accesso(self, chiamata):
        return await chiamata()


def _regola_anno():
    """Load the real school-year rule of the dates module."""
    sorgente = (_BASE / "dates.py").read_text(encoding="utf-8")
    spazio = {"__name__": "dates"}
    exec(sorgente, spazio)
    return spazio["in_school_year"]


def _carica(istanze, anni=None):
    """Run the real source of the service handler with stubs for Home Assistant."""
    sorgente = (_BASE / "__init__.py").read_text(encoding="utf-8")
    inizio = sorgente.index("    async def _scelte(call")
    fine = sorgente.index("    hass.services.async_register(", inizio)
    codice = textwrap.dedent(sorgente[inizio:fine])

    async def coordinatore_anno(hass, entry_id, base, anno, forza):
        chiave = f"{entry_id}:{anno}"
        if chiave not in (anni or {}):
            raise HomeAssistantError("year not available")
        return chiave, anni[chiave]

    spazio = {
        "asyncio": asyncio,
        "_in_school_year": _regola_anno(),
        "anno_effettivo": lambda coordinator: 2026,
        "_coordinatore_anno": coordinatore_anno,
        "hass": object(),
        "_coordinatori": lambda hass: istanze,
        "HomeAssistantError": HomeAssistantError,
        "ServiceCall": object,
        "puo_leggere": lambda hass, user, entry_id: True,
        "POLICY_READ": "read",
        "Unauthorized": Exception,
    }
    exec(codice, spazio)
    return spazio["leggi_comunicazione"]


def _chiama(servizio, **dati):
    return asyncio.run(servizio(SimpleNamespace(data=dati, context=SimpleNamespace(user_id=None))))


class NoticeboardEntryTests(unittest.TestCase):
    def setUp(self):
        self.a = FakeCoordinator("testo A", letto=False)
        self.b = FakeCoordinator("testo B", letto=True)
        self.servizio = _carica({"a": self.a, "b": self.b})

    def test_second_entry_is_read_when_selected(self):
        esito = _chiama(self.servizio, pub_id="100", entry_id="b")
        self.assertEqual(esito["testo"], "testo B")
        self.assertEqual(self.a.api.chiamate, [])
        self.assertEqual(self.a.aggiornamenti, 0)
        self.assertFalse(self.a.data["noticeboard"][0]["readStatus"])
        self.assertEqual(self.a.data["noticeboard"][0]["text"], "")
        self.assertEqual(len(self.b.api.chiamate), 1)
        self.assertEqual(self.b.data["noticeboard"][0]["text"], "testo B")

    def test_first_entry_is_read_when_selected(self):
        esito = _chiama(self.servizio, pub_id="100", entry_id="a")
        self.assertEqual(esito["testo"], "testo A")
        self.assertTrue(self.a.data["noticeboard"][0]["readStatus"])
        self.assertEqual(self.b.api.chiamate, [])
        self.assertEqual(self.b.aggiornamenti, 0)

    def test_missing_publication_does_not_touch_the_other_entry(self):
        altro = FakeCoordinator("testo", pub_id="200")
        servizio = _carica({"a": self.a, "b": altro})
        with self.assertRaises(HomeAssistantError):
            _chiama(servizio, pub_id="200", entry_id="a")
        self.assertEqual(altro.api.chiamate, [])
        self.assertEqual(altro.aggiornamenti, 0)
        self.assertEqual(altro.data["noticeboard"][0]["text"], "")

    def test_unknown_entry_is_an_error(self):
        with self.assertRaises(HomeAssistantError):
            _chiama(self.servizio, pub_id="100", entry_id="x")
        self.assertEqual(self.a.api.chiamate, [])
        self.assertEqual(self.b.api.chiamate, [])

    def test_entry_is_required_with_two_entries(self):
        with self.assertRaises(HomeAssistantError):
            _chiama(self.servizio, pub_id="100")
        self.assertEqual(self.a.api.chiamate, [])
        self.assertEqual(self.b.api.chiamate, [])

    def test_notice_with_loaded_text_is_marked_as_read(self):
        self.a.data["noticeboard"][0]["text"] = "testo dal portale"
        _chiama(self.servizio, pub_id="100", entry_id="a")
        self.assertEqual(len(self.a.api.chiamate), 1)
        self.assertTrue(self.a.data["noticeboard"][0]["readStatus"])
        self.assertEqual(self.a.aggiornamenti, 1)

    def test_uncertain_result_keeps_the_notice_unread(self):
        for testo in ("", "testo dal portale"):
            with self.subTest(testo=testo):
                incerto = FakeCoordinator(None)
                incerto.data["noticeboard"][0]["text"] = testo
                with self.assertRaises(HomeAssistantError):
                    _chiama(_carica({"a": incerto}), pub_id="100")
                self.assertFalse(incerto.data["noticeboard"][0]["readStatus"])
                self.assertEqual(incerto.data["noticeboard"][0]["text"], testo)
                self.assertEqual(incerto.aggiornamenti, 0)

    def test_single_entry_needs_no_entry_id(self):
        servizio = _carica({"a": self.a})
        self.assertEqual(_chiama(servizio, pub_id="100")["testo"], "testo A")


class NoticeboardYearTests(unittest.TestCase):
    """Two entries and their past year all have a notice with the same ID."""

    def setUp(self):
        self.a = FakeCoordinator("testo A")
        self.b = FakeCoordinator("testo B")
        self.a_2025 = FakeCoordinator("testo A 2025", data="2025-10-01")
        self.b_2025 = FakeCoordinator("testo B 2025", data="2025-10-01")
        self.tutti = (self.a, self.b, self.a_2025, self.b_2025)
        self.servizio = _carica(
            {"a": self.a, "b": self.b}, {"a:2025": self.a_2025, "b:2025": self.b_2025}
        )

    def _letti(self):
        return [c for c in self.tutti if c.api.chiamate]

    def test_past_year_of_the_selected_entry_is_read(self):
        esito = _chiama(self.servizio, pub_id="100", entry_id="b", anno=2025)
        self.assertEqual(esito["testo"], "testo B 2025")
        self.assertEqual(self._letti(), [self.b_2025])
        self.assertTrue(self.b_2025.data["noticeboard"][0]["readStatus"])

    def test_current_year_uses_the_configured_entry(self):
        esito = _chiama(self.servizio, pub_id="100", entry_id="b", anno=2026)
        self.assertEqual(esito["testo"], "testo B")
        self.assertEqual(self._letti(), [self.b])

    def test_invalid_target_is_an_error_without_fallback(self):
        for dati in (
            {"entry_id": "b:2025"},
            {"entry_id": "x", "anno": 2025},
            {"entry_id": "b", "anno": 2024},
            {"anno": 2025},
        ):
            with self.subTest(dati=dati):
                with self.assertRaises(HomeAssistantError):
                    _chiama(self.servizio, pub_id="100", **dati)
                self.assertEqual(self._letti(), [])


def _voce(codice, data):
    return {"pubId": "100", "evtCode": codice, "readStatus": False, "cntTitle": codice,
            "pubDT": data}


class NoticeboardMatchTests(unittest.TestCase):
    """One list holds notices of more than one school year."""

    def _prova(self, voci):
        coordinatore = FakeCoordinator("testo")
        coordinatore.data["noticeboard"] = voci
        return coordinatore, _carica({"a": coordinatore}, {"a:2025": coordinatore})

    def _rifiutata(self, voci, pub_id="100", **dati):
        coordinatore, servizio = self._prova(voci)
        with self.assertRaises(HomeAssistantError) as errore:
            _chiama(servizio, pub_id=pub_id, entry_id="a", **dati)
        self.assertEqual(coordinatore.api.chiamate, [])
        self.assertEqual(coordinatore.aggiornamenti, 0)
        self.assertFalse(any(v["readStatus"] for v in voci))
        return str(errore.exception)

    def test_only_the_notice_of_the_requested_year_is_sent(self):
        for anno, codice in ((2025, "OLD"), (2026, "NEW")):
            with self.subTest(anno=anno):
                voci = [_voce("NEW", "2026-09-01T08:00:00"), _voce("OLD", "2026-08-31T08:00:00")]
                coordinatore, servizio = self._prova(voci)
                esito = _chiama(servizio, pub_id="100", entry_id="a", anno=anno)
                self.assertEqual(coordinatore.api.chiamate, [(codice, "100")])
                self.assertEqual(esito["titolo"], codice)
                self.assertEqual([v["cntTitle"] for v in voci if v["readStatus"]], [codice])

    def test_missing_invalid_or_other_year_date_stops_the_write(self):
        for data in (None, "", "non una data", "2026-13-01", "2025-08-31", "2026-09-01"):
            with self.subTest(data=data):
                errore = self._rifiutata([_voce("CF", data)], anno=2025)
                self.assertIn("data assente, non valida", errore)

    def test_unknown_id_stops_the_write(self):
        errore = self._rifiutata([_voce("CF", "2025-10-01")], pub_id="999", anno=2025)
        self.assertIn("non trovata", errore)

    def test_two_matches_stop_the_write(self):
        voci = [_voce("CF", "2025-10-01"), _voce("AL", "2025-11-01")]
        for dati in ({"anno": 2025}, {}):
            with self.subTest(dati=dati):
                self.assertIn("più voci", self._rifiutata(voci, **dati))


class _ErroreRete(Exception):
    pass


class _Guasto:
    """A POST that raises before the portal answers."""

    def __init__(self, errore):
        self.errore = errore

    async def __aenter__(self):
        raise self.errore

    async def __aexit__(self, *exc):
        return False


class _NonJson(_Risposta):
    async def json(self, content_type=None):
        raise ValueError("not JSON")


class NoticeboardConfirmationTests(unittest.TestCase):
    """The real client with a cached text: only the portal confirms a read."""

    def _prova(self, risposta, stato):
        sessione = _Sessione({BASE_HOST: risposta})
        coordinatore = FakeCoordinator(None, letto=stato)
        coordinatore.api = _client(sessione, None)
        voce = coordinatore.data["noticeboard"][0]
        coordinatore.api.ricorda_testo(voce, "in cache")
        voce["text"] = "in cache"
        return sessione, coordinatore, voce, _carica({"a": coordinatore})

    def test_confirmation_of_the_portal_marks_the_notice_as_read(self):
        for stato in (False, None):
            with self.subTest(stato=stato):
                sessione, coordinatore, voce, servizio = self._prova(
                    _Risposta(200, {"item": {"text": "nuovo"}}), stato
                )
                self.assertEqual(_chiama(servizio, pub_id="100")["testo"], "nuovo")
                self.assertEqual(len(sessione.chiamate), 1)
                self.assertIs(voce["readStatus"], True)
                self.assertEqual(voce["text"], "nuovo")
                # the next preview gets the new text, not the old one
                self.assertEqual(list(coordinatore.api._testi.values()), ["nuovo"])
                self.assertEqual(coordinatore.aggiornamenti, 1)

    def test_without_confirmation_the_local_state_does_not_change(self):
        risposte = {
            "rejected": _Risposta(403, None),
            "server error": _Risposta(500, None),
            "unknown status": _Risposta(299, {"item": {"text": "nuovo"}}),
            "malformed": _Risposta(200, {"item": {}}),
            "not JSON": _NonJson(200, None),
            "network": _Guasto(_ErroreRete("network")),
            "timeout": _Guasto(TimeoutError()),
        }
        # another test file can leave a stub of aiohttp without ClientError
        finto = SimpleNamespace(ClientError=_ErroreRete)
        for nome, risposta in risposte.items():
            for stato in (False, None):
                with self.subTest(nome=nome, stato=stato), mock.patch.object(api, "aiohttp", finto):
                    sessione, coordinatore, voce, servizio = self._prova(risposta, stato)
                    with self.assertRaises(HomeAssistantError):
                        _chiama(servizio, pub_id="100")
                    self.assertEqual(len(sessione.chiamate), 1)
                    self.assertIs(voce["readStatus"], stato)
                    self.assertEqual(voce["text"], "in cache")
                    self.assertEqual(coordinatore.aggiornamenti, 0)

    def test_failed_login_is_a_service_error(self):
        sessione, coordinatore, voce, servizio = self._prova(_Risposta(200, None), False)
        coordinatore.api.token = None

        async def login():
            raise api.CvvDashboardApiError("login")

        coordinatore.api.login = login
        with self.assertRaises(HomeAssistantError):
            _chiama(servizio, pub_id="100")
        self.assertEqual(sessione.chiamate, [])
        self.assertIs(voce["readStatus"], False)
        self.assertEqual(coordinatore.aggiornamenti, 0)


class NoticeboardRefreshTests(unittest.IsolatedAsyncioTestCase):
    """The real coordinator and the real service, with a refresh at the same time."""

    async def asyncSetUp(self):
        classe = _MODULI["coordinator"].CvvDashboardCoordinator
        self.c = classe(None, "user", "password")
        self.c.api.token = "token"
        self.c.data = {"noticeboard": [_voce("CF", "2026-10-01")]}
        self.c.async_set_updated_data = mock.Mock()
        self.servizio = _carica({"a": self.c})
        self.richieste = []
        self.letta_sul_portale = False
        self.esito = "testo"
        self.richiesta_partita = asyncio.Event()
        self.risposta = asyncio.Event()
        self.scarico_partito = asyncio.Event()
        self.scarico_finito = asyncio.Event()
        # None: the download has the state that the portal has when the download starts
        self.elenco = None

        async def leggi(evt, pub):
            self.richieste.append((evt, pub))
            self.richiesta_partita.set()
            await self.risposta.wait()
            self.letta_sul_portale = self.esito is not None
            return self.esito

        async def scarica():
            voci = self.elenco
            if voci is None:
                voci = [{**_voce("CF", "2026-10-01"), "readStatus": self.letta_sul_portale}]
            self.scarico_partito.set()
            await self.scarico_finito.wait()
            return {"noticeboard": voci}

        self.c.api.leggi_comunicazione = leggi
        self.c._scarica_dati = scarica

    def _leggi(self):
        chiamata = SimpleNamespace(data={"pub_id": "100"}, context=SimpleNamespace(user_id=None))
        return asyncio.create_task(self.servizio(chiamata))

    async def _lascia_avanzare(self):
        for _ in range(5):
            await asyncio.sleep(0)

    async def test_a_refresh_during_the_request_keeps_the_read_state(self):
        lettura = self._leggi()
        await self.richiesta_partita.wait()
        self.scarico_finito.set()
        aggiornamento = asyncio.create_task(self.c.async_refresh())
        await self._lascia_avanzare()
        self.assertFalse(self.scarico_partito.is_set())
        self.risposta.set()
        await asyncio.gather(lettura, aggiornamento)
        self.assertIs(self.c.data["noticeboard"][0]["readStatus"], True)
        self.assertEqual(len(self.richieste), 1)

    async def test_the_result_goes_to_the_row_of_the_running_refresh(self):
        vecchia = self.c.data["noticeboard"][0]
        aggiornamento = asyncio.create_task(self.c.async_refresh())
        await self.scarico_partito.wait()
        lettura = self._leggi()
        await self._lascia_avanzare()
        self.assertEqual(self.richieste, [])
        self.risposta.set()
        self.scarico_finito.set()
        await asyncio.gather(aggiornamento, lettura)
        self.assertIs(self.c.data["noticeboard"][0]["readStatus"], True)
        self.assertEqual(self.c.data["noticeboard"][0]["text"], "testo")
        self.assertIs(vecchia["readStatus"], False)
        self.assertEqual(len(self.richieste), 1)

    async def test_a_missing_or_ambiguous_notice_after_the_refresh_changes_nothing(self):
        for voci in (
            [{**_voce("CF", "2026-10-01"), "pubId": "200"}],
            [_voce("CF", "2026-10-01"), _voce("AL", "2026-10-02")],
        ):
            with self.subTest(voci=len(voci), pub_id=voci[0]["pubId"]):
                self.elenco = voci
                self.scarico_partito.clear()
                self.scarico_finito.clear()
                aggiornamento = asyncio.create_task(self.c.async_refresh())
                await self.scarico_partito.wait()
                lettura = self._leggi()
                await self._lascia_avanzare()
                self.scarico_finito.set()
                await aggiornamento
                with self.assertRaises(HomeAssistantError):
                    await lettura
                self.assertEqual(self.richieste, [])
                self.assertFalse(any(v["readStatus"] for v in voci))

    async def test_an_uncertain_result_stays_uncertain_after_the_refresh(self):
        self.esito = None
        lettura = self._leggi()
        await self.richiesta_partita.wait()
        self.scarico_finito.set()
        aggiornamento = asyncio.create_task(self.c.async_refresh())
        self.risposta.set()
        with self.assertRaises(HomeAssistantError):
            await lettura
        await aggiornamento
        self.assertIs(self.c.data["noticeboard"][0]["readStatus"], False)
        self.assertEqual(len(self.richieste), 1)


class NoticeboardSingleRequestTests(unittest.TestCase):
    """A fixed past year has two servers. An uncertain result stops the requests."""

    def test_an_uncertain_result_sends_no_second_request(self):
        risposte = {
            "server error": _Risposta(500, None),
            "unknown status": _Risposta(299, None),
            "malformed": _Risposta(200, {"item": {}}),
            "not JSON": _NonJson(200, None),
            "network": _Guasto(_ErroreRete("network")),
        }
        finto = SimpleNamespace(ClientError=_ErroreRete)
        for nome, risposta in risposte.items():
            with self.subTest(nome=nome), mock.patch.object(api, "aiohttp", finto):
                sessione = _Sessione({
                    "web25.spaggiari.eu": risposta,
                    BASE_HOST: _Risposta(200, {"item": {"text": "testo"}}),
                })
                client = _client(sessione, 2025)
                self.assertIsNone(asyncio.run(client.leggi_comunicazione("CF", 7)))
                self.assertEqual([h for h, _ in sessione.chiamate], ["web25.spaggiari.eu"])


class CardBindingTests(unittest.TestCase):
    def test_card_sends_the_entry_with_the_read_request(self):
        scheda = (_BASE / "www" / "cvv-dashboard-card.js").read_text(encoding="utf-8")
        self.assertIn("pub_id: String(b.dataset.leggi), ...bersaglio", scheda)
        self.assertIn('data-entry="${this._esc(', scheda)

    def test_read_service_accepts_the_year(self):
        sorgente = (_BASE / "__init__.py").read_text(encoding="utf-8")
        schema = sorgente[sorgente.index("SCHEMA_LEGGI = "):sorgente.index("SCHEMA_ISTANZA = ")]
        self.assertIn('vol.Optional("anno")', schema)

    def test_noticeboard_attributes_carry_the_entry(self):
        sensore = (_BASE / "sensor.py").read_text(encoding="utf-8")
        classe = sensore[sensore.index("class NoticeboardSensor"):sensore.index("class NotesSensor")]
        self.assertIn('"entry_id": self._entry_id', classe)


if __name__ == "__main__":
    unittest.main()
