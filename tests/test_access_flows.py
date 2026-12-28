# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the download view and of the services with two students and made-up users.
# The real code runs. Home Assistant is replaced by small stubs.
# Run: python -m unittest discover -s tests
import asyncio
import importlib.util
import pathlib
import sys
import types
import unittest
from unittest import mock

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"
_PKG = "cvvflows"

_ENTITA = {}  # entry_id -> list of entity objects


class _Unauthorized(Exception):
    def __init__(self, context=None, permission=None):
        super().__init__("unauthorized")
        self.permission = permission


class _HAError(Exception):
    pass


class _InPausa(Exception):
    """Stands for CvvDashboardLoginInPausa."""

    in_pausa = True


class _Risposta(Exception):
    """Stands for web.Response (and for web.HTTPFound, which is raised)."""

    def __init__(self, body=None, status=200, text=None, **kwargs):
        super().__init__(text or body)
        self.status = status
        self.text = text
        self.body = body


class _Reindirizza(_Risposta):
    def __init__(self, location):
        super().__init__(status=302, text=location)
        self.location = location


class _Coordinatore:
    """Stands for CvvDashboardCoordinator: one student."""

    successo_a = None
    errore_a = None

    def __init__(self, nome):
        self.nome = nome
        self.id_unico = "1" if nome.startswith("A") else "2"
        self.data = {
            "noticeboard": [{"pubId": "7", "evtCode": "CF", "cntTitle": nome,
                             "pubDT": "2026-11-01", "attachments": []}],
            "scrutini": [{"descrizione": nome}],
        }
        self.api = mock.Mock()
        self.api.get_download_url = mock.AsyncMock(return_value=f"https://cdn.test/{nome}")
        self.api.leggi_comunicazione = mock.AsyncMock(return_value=f"testo {nome}")
        self.web = mock.Mock()
        self.web.async_scarica_scrutinio = mock.AsyncMock(return_value=(b"%PDF", "application/pdf"))
        self.async_testi_bacheca = mock.AsyncMock(return_value={"completate": 1})
        self.async_request_refresh = mock.AsyncMock()
        self.async_set_updated_data = mock.Mock()
        self.blocco_dati = asyncio.Lock()

    async def async_con_accesso(self, chiamata):
        return await chiamata()


class _Entita:
    def __init__(self, entity_id, platform="cvv_dashboard", domain="sensor"):
        self.entity_id = entity_id
        self.platform = platform
        self.domain = domain


class _Utente:
    def __init__(self, leggibili, admin=False):
        self.is_admin = admin
        self.permissions = mock.Mock()
        self.permissions.check_entity = lambda entity_id, policy: (
            policy == "read" and entity_id in leggibili
        )


def _modulo(nome, **attributi):
    modulo = types.ModuleType(nome)
    modulo.__dict__.update(attributi)
    return modulo


def _carica():
    registro = _modulo(
        "homeassistant.helpers.entity_registry",
        async_get=lambda hass: None,
        async_entries_for_config_entry=lambda reg, entry_id: _ENTITA.get(entry_id, []),
    )
    web = _modulo("aiohttp.web", Response=_Risposta, HTTPFound=_Reindirizza, StreamResponse=object)
    helpers = _modulo("homeassistant.helpers", entity_registry=registro)
    stub = {
        "voluptuous": mock.MagicMock(),
        "aiohttp": _modulo("aiohttp", web=web),
        "aiohttp.web": web,
        "homeassistant": _modulo("homeassistant"),
        "homeassistant.auth": _modulo("homeassistant.auth"),
        "homeassistant.auth.permissions": _modulo("homeassistant.auth.permissions"),
        "homeassistant.auth.permissions.const": _modulo(
            "homeassistant.auth.permissions.const", POLICY_READ="read"
        ),
        "homeassistant.components": mock.MagicMock(),
        "homeassistant.components.frontend": mock.MagicMock(),
        "homeassistant.components.http": _modulo(
            "homeassistant.components.http", HomeAssistantView=object, StaticPathConfig=object
        ),
        "homeassistant.config_entries": mock.MagicMock(),
        "homeassistant.core": _modulo(
            "homeassistant.core", HomeAssistant=object, ServiceCall=object,
            SupportsResponse=mock.MagicMock(),
        ),
        "homeassistant.exceptions": _modulo(
            "homeassistant.exceptions", HomeAssistantError=_HAError, Unauthorized=_Unauthorized
        ),
        "homeassistant.helpers": helpers,
        "homeassistant.helpers.config_validation": mock.MagicMock(),
        "homeassistant.helpers.entity_registry": registro,
        "homeassistant.loader": mock.MagicMock(),
        _PKG: _modulo(_PKG),
    }
    stub[_PKG].__path__ = [str(_DIR)]
    # the decorators keep the real function, so that the tests can call a command
    stub["homeassistant.components"].websocket_api = types.SimpleNamespace(
        websocket_command=lambda schema: (lambda funzione: funzione),
        async_response=lambda funzione: funzione,
        async_register_command=lambda hass, funzione: None,
    )
    for nome in ("coordinator", "migration", "sensor", "talks"):
        stub[f"{_PKG}.{nome}"] = mock.MagicMock()
    stub[f"{_PKG}.coordinator"].CvvDashboardCoordinator = _Coordinatore
    moduli = {}
    with mock.patch.dict(sys.modules, stub):
        for nome in ("const", "access", "download", "__init__"):
            nome_completo = _PKG if nome == "__init__" else f"{_PKG}.{nome}"
            spec = importlib.util.spec_from_file_location(
                nome_completo, _DIR / f"{nome}.py",
                submodule_search_locations=[str(_DIR)] if nome == "__init__" else None,
            )
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[nome_completo] = modulo
            spec.loader.exec_module(modulo)
            moduli[nome] = modulo
    return moduli


_MODULI = _carica()
_impronta = _MODULI["download"].impronta_scrutinio
_DOMINIO = _MODULI["const"].DOMAIN


def _run(coro):
    return asyncio.run(coro)


class _Hass:
    def __init__(self, utenti):
        self.coord_a = _Coordinatore("A")
        self.coord_b = _Coordinatore("B")
        self.coord_b_anno = _Coordinatore("B2025")
        self.data = {
            _DOMINIO: {
                "entry_a": self.coord_a,
                "entry_b": self.coord_b,
                "_anni": {"entry_b:2025": {"coord": self.coord_b_anno}},
            }
        }
        self.auth = mock.Mock()
        self.auth.async_get_user = mock.AsyncMock(side_effect=lambda uid: utenti.get(uid))
        self.servizi = {}
        self.services = mock.Mock()
        self.services.has_service = lambda dominio, nome: False
        self.services.async_register = lambda dominio, nome, funzione, **kw: self.servizi.update(
            {nome: funzione}
        )


class _Chiamata:
    def __init__(self, dati, user_id):
        self.data = dati
        self.context = types.SimpleNamespace(user_id=user_id)


def _prepara():
    _ENTITA.clear()
    _ENTITA["entry_a"] = [_Entita("sensor.a_voti"), _Entita("sensor.a_bacheca")]
    _ENTITA["entry_b"] = [_Entita("sensor.b_voti"), _Entita("sensor.b_bacheca")]
    utenti = {
        "lettore_a": _Utente({"sensor.a_voti", "sensor.a_bacheca"}),
        "lettore_b": _Utente({"sensor.b_voti", "sensor.b_bacheca"}),
        "nessuno": _Utente(set()),
        "admin": _Utente(set(), admin=True),
    }
    return _Hass(utenti), utenti


class DownloadViewTests(unittest.TestCase):
    def setUp(self):
        self.hass, self.utenti = _prepara()
        self.vista = _MODULI["download"].CvvDashboardDownloadView(self.hass)

    def _get(self, utente, entry_id, **extra):
        query = {"entry_id": entry_id, "kind": "noticeboard", "evt": "CF", "pub": "7", "num": "1"}
        query.update(extra)
        richiesta = types.SimpleNamespace(query=query, get=lambda k, d=None: {"hass_user": utente}.get(k, d))
        try:
            return _run(self.vista.get(richiesta))
        except _Risposta as risposta:
            return risposta

    def test_reader_of_a_gets_a_and_not_b(self):
        utente = self.utenti["lettore_a"]
        ok = self._get(utente, "entry_a")
        self.assertEqual(ok.status, 302)
        self.assertEqual(ok.location, "https://cdn.test/A")
        negato = self._get(utente, "entry_b")
        self.assertEqual(negato.status, 403)
        self.hass.coord_b.api.get_download_url.assert_not_called()

    def test_login_pause_gives_a_clear_download_error(self):
        self.hass.coord_a.async_con_accesso = mock.AsyncMock(side_effect=_InPausa("dettaglio"))
        with self.assertLogs(_MODULI["download"].__name__, "WARNING"):
            risposta = self._get(self.utenti["lettore_a"], "entry_a")
        # the response has the constant text, not the text of the exception
        self.assertEqual(
            (risposta.status, risposta.text),
            (503, _MODULI["const"].TESTO_LOGIN_IN_PAUSA),
        )
        self.hass.coord_a.api.get_download_url.assert_not_called()

    def test_login_pause_gives_a_clear_service_error(self):
        _MODULI["__init__"]._registra_servizi(self.hass)
        self.hass.coord_a.async_con_accesso = mock.AsyncMock(side_effect=_InPausa("pausa"))
        chiamata = _Chiamata({"pub_id": "7", "entry_id": "entry_a"}, "lettore_a")
        with self.assertRaisesRegex(_HAError, "^pausa$"):
            _run(self.hass.servizi["leggi_comunicazione"](chiamata))
        self.hass.coord_a.api.leggi_comunicazione.assert_not_called()

    def test_year_key_uses_the_real_entry(self):
        self.assertEqual(self._get(self.utenti["lettore_b"], "entry_b:2025").status, 302)
        self.assertEqual(self._get(self.utenti["lettore_a"], "entry_b:2025").status, 403)
        self.hass.coord_b_anno.api.get_download_url.assert_called_once()

    def _ref(self, entry_id, documento):
        return _impronta(entry_id, documento)

    def test_report_download_is_checked(self):
        ref = self._ref("entry_b", {"descrizione": "B"})
        negato = self._get(self.utenti["lettore_a"], "entry_b", kind="scrutinio", ref=ref)
        self.assertEqual(negato.status, 403)
        self.hass.coord_b.web.async_scarica_scrutinio.assert_not_called()
        ok = self._get(self.utenti["lettore_b"], "entry_b", kind="scrutinio", ref=ref)
        self.assertEqual(ok.status, 200)
        nessuno = self._get(self.utenti["nessuno"], "entry_b", kind="scrutinio", ref=ref)
        self.assertEqual(nessuno.status, 403)

    def test_report_link_follows_the_document_not_the_position(self):
        coord = self.hass.coord_b
        vecchio = {"descrizione": "Vecchio", "anno": "2025"}
        nuovo = {"descrizione": "Nuovo", "anno": "2026"}
        ref = self._ref("entry_b", vecchio)
        utente = self.utenti["lettore_b"]
        coord.data["scrutini"] = [vecchio]
        self._get(utente, "entry_b", kind="scrutinio", ref=ref)
        # a new report before the old one
        coord.data["scrutini"] = [nuovo, vecchio]
        self._get(utente, "entry_b", kind="scrutinio", ref=ref)
        # reordered list
        coord.data["scrutini"] = [vecchio, nuovo]
        self._get(utente, "entry_b", kind="scrutinio", ref=ref)
        chiamate = coord.web.async_scarica_scrutinio.call_args_list
        self.assertEqual([c.args[0] for c in chiamate], [vecchio] * 3)

    def test_report_link_not_found_without_exact_match(self):
        coord = self.hass.coord_b
        utente = self.utenti["lettore_b"]
        doc = {"descrizione": "Doc", "anno": "2026"}
        ref = self._ref("entry_b", doc)
        coord.web.async_scarica_scrutinio.reset_mock()
        casi = {
            "removed": [],
            "changed": [{"descrizione": "Doc", "anno": "2025"}],
            "duplicate": [doc, dict(doc)],
        }
        for nome, elenco in casi.items():
            coord.data["scrutini"] = elenco
            with self.subTest(nome):
                risposta = self._get(utente, "entry_b", kind="scrutinio", ref=ref)
                self.assertEqual(risposta.status, 404)
        coord.data["scrutini"] = [doc]
        for ref_errato in (None, "", "0", "x" * 32):
            with self.subTest(ref=ref_errato):
                extra = {} if ref_errato is None else {"ref": ref_errato}
                risposta = self._get(utente, "entry_b", kind="scrutinio", **extra)
                self.assertEqual(risposta.status, 404)
        # the old index parameter selects nothing
        self.assertEqual(self._get(utente, "entry_b", kind="scrutinio", indice="0").status, 404)
        coord.web.async_scarica_scrutinio.assert_not_called()

    def test_report_reference_is_bound_to_the_entry(self):
        doc = {"descrizione": "Doc", "anno": "2026"}
        self.assertNotEqual(self._ref("entry_a", doc), self._ref("entry_b", doc))
        self.assertNotEqual(
            self._ref("entry_b", doc), self._ref("entry_b", {**doc, "anno": "2025"})
        )
        self.hass.coord_b.data["scrutini"] = [doc]
        risposta = self._get(
            self.utenti["lettore_b"], "entry_b", kind="scrutinio",
            ref=self._ref("entry_a", doc),
        )
        self.assertEqual(risposta.status, 404)

    def test_user_without_permission_or_missing_user_is_denied(self):
        self.assertEqual(self._get(self.utenti["nessuno"], "entry_a").status, 403)
        self.assertEqual(self._get(None, "entry_a").status, 403)

    def test_admin_reads_both(self):
        admin = self.utenti["admin"]
        self.assertEqual(self._get(admin, "entry_a").status, 302)
        self.assertEqual(self._get(admin, "entry_b").status, 302)


class _Registro:
    """Entity registry with the Grades and Notes sensors of two students."""

    def __init__(self):
        self.voci = {}
        for lettera, student_id in (("a", "1"), ("b", "2")):
            for chiave, nome in (("grades", "voti"), ("notes", "note")):
                entity_id = f"sensor.{lettera}_{nome}"
                self.voci[entity_id] = types.SimpleNamespace(
                    entity_id=entity_id, platform=_DOMINIO,
                    unique_id=f"cvv_{chiave}_{student_id}",
                    config_entry_id=f"entry_{lettera}",
                )

    def async_get(self, entity_id):
        return self.voci.get(entity_id)

    def async_get_entity_id(self, dominio, piattaforma, unique_id):
        return next((k for k, v in self.voci.items() if v.unique_id == unique_id), None)


class ReadNoteCommandTests(unittest.TestCase):
    def setUp(self):
        self.hass, self.utenti = _prepara()
        self.modulo = _MODULI["__init__"]
        self.utenti["lettore_a"] = _Utente({"sensor.a_voti", "sensor.a_note"})
        self.utenti["lettore_b"] = _Utente({"sensor.b_voti", "sensor.b_note"})
        for coordinator in (self.hass.coord_a, self.hass.coord_b, self.hass.coord_b_anno):
            coordinator.async_leggi_nota = mock.AsyncMock(
                return_value={"esito": "letta", "testo": coordinator.nome}
            )

    def _chiama(self, utente, entity_id, **extra):
        connessione = mock.Mock()
        connessione.user = self.utenti[utente]
        connessione.user.id = utente
        messaggio = {"id": 1, "entity_id": entity_id, "note_key": "k", **extra}
        errore = type("U", (Exception,), {"__init__": lambda self, **kw: None})
        with mock.patch.object(self.modulo.er, "async_get", lambda hass: _Registro()), \
             mock.patch.object(self.modulo, "anno_effettivo", lambda c: 2026), \
             mock.patch.object(self.modulo, "Unauthorized", errore):
            try:
                _run(self.modulo._ws_leggi_nota(self.hass, connessione, messaggio))
            except errore:
                return "negato"
        if connessione.send_error.called:
            return connessione.send_error.call_args.args[1]
        return connessione.send_result.call_args.args[1]

    def test_reader_reads_the_note_of_the_selected_student(self):
        self.assertEqual(self._chiama("lettore_a", "sensor.a_voti")["testo"], "A")
        self.hass.coord_a.async_leggi_nota.assert_awaited_once_with("k")
        self.hass.coord_b.async_leggi_nota.assert_not_called()

    def test_user_without_permission_sends_nothing(self):
        for utente in ("lettore_a", "nessuno"):
            self.assertEqual(self._chiama(utente, "sensor.b_note"), "negato")
        self.hass.coord_b.async_leggi_nota.assert_not_called()

    def test_selected_year_uses_the_coordinator_of_that_year(self):
        self.assertEqual(self._chiama("lettore_b", "sensor.b_note", anno=2025)["testo"], "B2025")
        self.hass.coord_b.async_leggi_nota.assert_not_called()

    def test_year_without_data_does_not_use_another_year(self):
        risposta = self._chiama("admin", "sensor.a_note", anno=2024)
        self.assertEqual(risposta["esito"], "non_trovata")
        self.hass.coord_a.async_leggi_nota.assert_not_called()

    def test_unknown_entity_is_refused(self):
        self.assertEqual(self._chiama("admin", "sensor.altro"), "entity_not_found")

    def test_an_entity_of_an_earlier_server_gets_no_data(self):
        self.hass.coord_a.id_unico = "1_sm"
        self.assertEqual(self._chiama("admin", "sensor.a_note"), "entity_not_found")
        self.hass.coord_a.async_leggi_nota.assert_not_called()


class _RegistroCard(_Registro):
    """Entity registry with every sensor that the card data command checks."""

    def __init__(self):
        super().__init__()
        for lettera, student_id in (("a", "1"), ("b", "2")):
            for chiave in _MODULI["__init__"].CARD_SENSOR_KEYS:
                if chiave in ("grades", "notes"):
                    continue
                entity_id = f"sensor.{lettera}_{chiave}"
                self.voci[entity_id] = types.SimpleNamespace(
                    entity_id=entity_id, platform=_DOMINIO,
                    unique_id=f"cvv_{chiave}_{student_id}",
                    config_entry_id=f"entry_{lettera}",
                )


class CardDataYearTests(unittest.TestCase):
    """The card can ask for a year without a local sensor. The server decides."""

    def setUp(self):
        self.hass, self.utenti = _prepara()
        self.modulo = _MODULI["__init__"]
        self.registro = _RegistroCard()
        for lettera in ("a", "b"):
            self.utenti[f"lettore_{lettera}"] = _Utente(
                {k for k in self.registro.voci if k.startswith(f"sensor.{lettera}_")}
            )
        self.hass.coord_a.api.anni_disponibili = mock.Mock(return_value=[2026])
        self.hass.coord_b.api.anni_disponibili = mock.Mock(return_value=[2026, 2025])
        self.hass.coord_b_anno.async_refresh = mock.AsyncMock()
        self.hass.data[_DOMINIO]["_anni"]["entry_b:2025"].update(lock=asyncio.Lock())

    def _chiama(self, utente, entity_id, anno):
        connessione = mock.Mock()
        connessione.user = self.utenti[utente]
        connessione.user.id = utente
        messaggio = {"id": 1, "entity_id": entity_id, "anno": anno}
        errore = type("U", (Exception,), {"__init__": lambda self, **kw: None})
        with mock.patch.object(self.modulo.er, "async_get", lambda hass: self.registro), \
             mock.patch.object(self.modulo, "anno_effettivo", lambda c: 2026), \
             mock.patch.object(self.modulo, "card_data", lambda c, chiave: (c.nome, chiave)), \
             mock.patch.object(self.modulo, "Unauthorized", errore):
            try:
                _run(self.modulo._ws_dati_card(self.hass, connessione, messaggio))
            except errore:
                connessione.send_result.assert_not_called()
                return "negato"
        if connessione.send_error.called:
            connessione.send_result.assert_not_called()
            return connessione.send_error.call_args.args[1]
        return connessione.send_result.call_args.args[1]

    def test_reader_gets_a_listed_year_of_the_own_student(self):
        self.assertEqual(
            self._chiama("lettore_b", "sensor.b_voti", 2025), ("B2025", "entry_b:2025")
        )

    def test_the_current_year_uses_the_configured_coordinator(self):
        self.assertEqual(self._chiama("lettore_b", "sensor.b_voti", 2026), ("B", "entry_b"))
        self.hass.coord_b_anno.async_refresh.assert_not_called()

    def test_reader_of_another_account_gets_no_data(self):
        for anno in (2026, 2025):
            with self.subTest(anno=anno):
                self.assertEqual(self._chiama("lettore_a", "sensor.b_voti", anno), "negato")
        self.hass.coord_b_anno.async_refresh.assert_not_called()

    def test_year_of_another_account_is_not_available(self):
        self.assertEqual(
            self._chiama("lettore_a", "sensor.a_voti", 2025), "anno_non_disponibile"
        )
        self.assertNotIn("entry_a:2025", self.hass.data[_DOMINIO]["_anni"])
        self.hass.coord_b_anno.async_refresh.assert_not_called()


    def test_temporary_failure_has_its_own_code_and_the_pause(self):
        connessione = mock.Mock()
        connessione.user = self.utenti["lettore_b"]
        connessione.user.id = "lettore_b"
        errore = self.modulo._ErroreAnnoTemporaneo(120)
        messaggio = {"id": 1, "entity_id": "sensor.b_voti", "anno": 2025}
        with mock.patch.object(self.modulo.er, "async_get", lambda hass: self.registro), \
             mock.patch.object(self.modulo, "anno_effettivo", lambda c: 2026), \
             mock.patch.object(
                 self.modulo, "_coordinatore_anno", mock.AsyncMock(side_effect=errore)
             ):
            _run(self.modulo._ws_dati_card(self.hass, connessione, messaggio))
        connessione.send_result.assert_not_called()
        self.assertEqual(connessione.send_error.call_args.args[1], "anno_errore_temporaneo")
        self.assertEqual(
            connessione.send_error.call_args.kwargs["translation_placeholders"],
            {"riprova_tra": "120"},
        )

    def test_only_a_year_on_demand_gets_the_cache_expiry(self):
        self.hass.coord_b_anno.successo_a = 1000
        connessione = mock.Mock()
        connessione.user = self.utenti["lettore_b"]
        connessione.user.id = "lettore_b"
        for anno, atteso in ((2025, 1700), (2026, None)):
            with self.subTest(anno=anno), \
                 mock.patch.object(self.modulo.er, "async_get", lambda hass: self.registro), \
                 mock.patch.object(self.modulo, "anno_effettivo", lambda c: 2026), \
                 mock.patch.object(self.modulo, "CACHE_ANNO_SECONDI", 1800), \
                 mock.patch.object(self.modulo.time, "monotonic", return_value=1100), \
                 mock.patch.object(
                     self.modulo, "card_data", lambda c, chiave: {"aggiornamento": {}}
                 ):
                messaggio = {"id": 1, "entity_id": "sensor.b_voti", "anno": anno}
                _run(self.modulo._ws_dati_card(self.hass, connessione, messaggio))
                risposta = connessione.send_result.call_args.args[1]
                self.assertEqual(risposta["aggiornamento"].get("scade_tra"), atteso)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.hass, _ = _prepara()
        _MODULI["__init__"]._registra_servizi(self.hass)

    def _chiama(self, nome, dati, user_id):
        return _run(self.hass.servizi[nome](_Chiamata(dati, user_id)))

    def test_read_message_of_own_student(self):
        risultato = self._chiama("leggi_comunicazione", {"pub_id": "7", "entry_id": "entry_a"}, "lettore_a")
        self.assertEqual(risultato["testo"], "testo A")
        self.hass.coord_a.api.leggi_comunicazione.assert_awaited_once()

    def test_read_message_of_other_student_is_denied(self):
        with self.assertRaises(_Unauthorized):
            self._chiama("leggi_comunicazione", {"pub_id": "7", "entry_id": "entry_b"}, "lettore_a")
        self.hass.coord_b.api.leggi_comunicazione.assert_not_called()
        self.assertNotIn("text", self.hass.coord_b.data["noticeboard"][0])

    def test_read_message_of_past_year_of_other_student_is_denied(self):
        with self.assertRaises(_Unauthorized):
            self._chiama(
                "leggi_comunicazione",
                {"pub_id": "7", "entry_id": "entry_b", "anno": 2025}, "lettore_a",
            )
        self.hass.coord_b.api.leggi_comunicazione.assert_not_called()
        self.hass.coord_b_anno.api.leggi_comunicazione.assert_not_called()

    def test_read_message_without_entry_id_skips_unreadable_students(self):
        risultato = self._chiama("leggi_comunicazione", {"pub_id": "7"}, "lettore_b")
        self.assertEqual(risultato["testo"], "testo B")
        self.hass.coord_a.api.leggi_comunicazione.assert_not_called()

    def test_user_without_permission_is_denied_on_every_service(self):
        for nome in ("leggi_comunicazione", "carica_testi_bacheca", "aggiorna"):
            with self.subTest(servizio=nome):
                with self.assertRaises(_Unauthorized):
                    self._chiama(nome, {"pub_id": "7"} if nome == "leggi_comunicazione" else {}, "nessuno")
        self.hass.coord_a.api.leggi_comunicazione.assert_not_called()
        self.hass.coord_a.async_testi_bacheca.assert_not_called()
        self.hass.coord_a.async_request_refresh.assert_not_called()

    def test_load_texts_and_refresh_act_only_on_readable_students(self):
        self.assertEqual(self._chiama("carica_testi_bacheca", {}, "lettore_a"), {"completate": 1})
        self.hass.coord_a.async_testi_bacheca.assert_awaited_once()
        self.hass.coord_b.async_testi_bacheca.assert_not_called()
        self._chiama("aggiorna", {}, "lettore_b")
        self.hass.coord_b.async_request_refresh.assert_awaited_once()
        self.hass.coord_a.async_request_refresh.assert_not_called()

    def test_action_with_entry_id_acts_only_on_that_student(self):
        self.assertEqual(self._chiama("carica_testi_bacheca", {"entry_id": "entry_a"}, "admin"), {"completate": 1})
        self.hass.coord_a.async_testi_bacheca.assert_awaited_once()
        self.hass.coord_b.async_testi_bacheca.assert_not_called()
        self._chiama("aggiorna", {"entry_id": "entry_b"}, None)
        self.hass.coord_b.async_request_refresh.assert_awaited_once()
        self.hass.coord_a.async_request_refresh.assert_not_called()

    def test_action_with_year_uses_the_coordinator_of_that_entry_and_year(self):
        modulo = _MODULI["__init__"]
        cercati = []

        async def anno(hass, entry_id, base, anno_scelto, forza):
            cercati.append((entry_id, base, anno_scelto, forza))
            return f"{entry_id}:{anno_scelto}", self.hass.coord_b_anno

        with mock.patch.object(modulo, "anno_effettivo", return_value=2026), \
                mock.patch.object(modulo, "_coordinatore_anno", anno):
            self._chiama("aggiorna", {"entry_id": "entry_b", "anno": 2025}, "lettore_b")
        self.assertEqual(cercati, [("entry_b", self.hass.coord_b, 2025, True)])
        # the selection already refreshed the year coordinator
        self.hass.coord_b_anno.async_request_refresh.assert_not_called()
        self.hass.coord_b.async_request_refresh.assert_not_called()
        self.hass.coord_a.async_request_refresh.assert_not_called()

    def test_action_with_current_year_uses_the_configured_coordinator(self):
        modulo = _MODULI["__init__"]
        with mock.patch.object(modulo, "anno_effettivo", return_value=2026):
            self._chiama("aggiorna", {"entry_id": "entry_b", "anno": 2026}, "lettore_b")
        self.hass.coord_b.async_request_refresh.assert_awaited_once()
        self.hass.coord_b_anno.async_request_refresh.assert_not_called()

    def test_action_with_unknown_or_internal_key_is_an_error_without_fallback(self):
        for entry_id in ("entry_x", "entry_b:2025"):
            with self.subTest(entry_id=entry_id):
                with self.assertRaises(_HAError):
                    self._chiama("aggiorna", {"entry_id": entry_id}, "admin")
        self.hass.coord_a.async_request_refresh.assert_not_called()
        self.hass.coord_b.async_request_refresh.assert_not_called()
        self.hass.coord_b_anno.async_request_refresh.assert_not_called()

    def test_action_with_denied_entry_is_refused_without_fallback(self):
        with self.assertRaises(_Unauthorized):
            self._chiama("carica_testi_bacheca", {"entry_id": "entry_b", "anno": 2025}, "lettore_a")
        self.hass.coord_a.async_testi_bacheca.assert_not_called()
        self.hass.coord_b.async_testi_bacheca.assert_not_called()
        self.hass.coord_b_anno.async_testi_bacheca.assert_not_called()

    def _verifica_anno_senza_entry_id(self):
        modulo = _MODULI["__init__"]
        with mock.patch.object(modulo, "anno_effettivo", return_value=2026):
            for nome in ("leggi_comunicazione", "carica_testi_bacheca", "aggiorna"):
                dati = {"pub_id": "7"} if nome == "leggi_comunicazione" else {}
                # the current year of the entry needs entry_id too
                for anno in (2025, 2026):
                    with self.subTest(servizio=nome, anno=anno):
                        with self.assertRaisesRegex(_HAError, "entry_id insieme all'anno"):
                            self._chiama(nome, {**dati, "anno": anno}, "admin")
        self.hass.coord_a.api.leggi_comunicazione.assert_not_called()
        self.hass.coord_a.async_testi_bacheca.assert_not_called()
        self.hass.coord_a.async_request_refresh.assert_not_called()

    def test_year_without_entry_id_is_an_error(self):
        self._verifica_anno_senza_entry_id()

    def test_year_without_entry_id_is_an_error_with_one_entry(self):
        del self.hass.data[_DOMINIO]["entry_b"]
        self._verifica_anno_senza_entry_id()

    def test_one_entry_needs_no_entry_id_without_year(self):
        del self.hass.data[_DOMINIO]["entry_b"]
        self.assertEqual(
            self._chiama("leggi_comunicazione", {"pub_id": "7"}, "admin")["testo"], "testo A"
        )
        self.assertEqual(self._chiama("carica_testi_bacheca", {}, "admin"), {"completate": 1})
        self._chiama("aggiorna", {}, "admin")
        self.hass.coord_a.async_request_refresh.assert_awaited_once()

    def test_account_help_states_the_year_rule(self):
        # plain text read: the test run has no YAML package
        testo = (_DIR / "services.yaml").read_text(encoding="utf-8")
        campi = testo.split("    entry_id:\n")[1:]
        self.assertEqual(len(campi), 3)
        for campo in campi:
            account = " ".join(campo.split("    anno:\n")[0].split())
            self.assertIn("Required with a school year, also with only one configuration.", account)
            self.assertIn("required: false", account)

    def test_loading_texts_does_not_mark_a_notice_as_read(self):
        self._chiama("carica_testi_bacheca", {"entry_id": "entry_a"}, "admin")
        self.hass.coord_a.api.leggi_comunicazione.assert_not_called()
        self.assertNotIn("readStatus", self.hass.coord_a.data["noticeboard"][0])

    def test_admin_and_calls_without_user_keep_full_access(self):
        self.assertEqual(self._chiama("carica_testi_bacheca", {}, "admin"), {"completate": 2})
        self.assertEqual(self._chiama("carica_testi_bacheca", {}, None), {"completate": 2})


if __name__ == "__main__":
    unittest.main()
