"""Exercise the downloadable component with Home Assistant Core and a live local Stashbook."""

import re
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from threading import Thread
from zipfile import ZipFile

from homeassistant import bootstrap, config_entries, core, loader
from homeassistant.helpers import entity_registry
from homeassistant.setup import async_setup_component
from waitress import create_server

from app import create_app
from maintenance import home_assistant_zip


class HomeAssistantTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "inventory.sqlite3"
        app = create_app({"TESTING": True, "DATABASE": str(db)})
        self.db = sqlite3.connect(db)
        self.addCleanup(self.db.close)
        self.browser = app.test_client()
        self.browser.get("/admin/tools")
        self.key = self.issue("First")
        self.paths = []
        self.offline = False

        def serve(environ, start_response):
            self.paths.append(environ["PATH_INFO"])
            if self.offline:
                start_response("503 Service Unavailable", [])
                return [b""]
            return app(environ, start_response)

        self.server = create_server(serve, host="127.0.0.1", port=0)
        Thread(target=self.server.run, daemon=True).start()
        self.addCleanup(self.server.close)
        self.url = f"http://127.0.0.1:{self.server.effective_port}"
        with ZipFile(home_assistant_zip()) as archive:
            archive.extractall(tmp.name)
        # Exercise only the extracted ZIP, even when running from the repository root.
        original_path = sys.path.copy()
        self.addCleanup(setattr, sys, "path", original_path)
        root = Path(__file__).resolve().parents[2]
        sys.path[:] = [p for p in sys.path if Path(p).resolve() != root]
        self.hass = hass = core.HomeAssistant(tmp.name)
        loader.async_setup(hass)
        hass.config.skip_pip = True
        hass.config_entries = config_entries.ConfigEntries(hass, {})
        self.addAsyncCleanup(hass.async_stop, force=True)
        self.assertTrue(await bootstrap.async_load_base_functionality(hass))
        for domain in (*bootstrap.CORE_INTEGRATIONS, "network"):
            self.assertTrue(await async_setup_component(hass, domain, {}))
        self.flow = hass.config_entries.flow

    def issue(self, name):
        with self.browser.session_transaction() as state:
            data = {"action": "create_key", "name": name, "csrf_token": state["csrf_token"]}
        result = self.browser.post("/admin/tools", data=data)
        return re.search(r">(sb_[A-Za-z0-9_-]{43})<", result.get_data(as_text=True))[1]

    def states(self, entry):
        registry = entity_registry.async_get(self.hass)
        entities = entity_registry.async_entries_for_config_entry(registry, entry.entry_id)
        return {
            entity.unique_id.removeprefix(entry.unique_id + "_"): self.hass.states.get(
                entity.entity_id
            ).state
            for entity in entities if not entity.disabled
        }

    async def test_setup_polling_outage_and_reauth(self):
        form = await self.flow.async_init("stashbook", context={"source": "user"})
        self.assertTrue(
            Path(sys.modules["custom_components.stashbook"].__file__).is_relative_to(
                self.hass.config.config_dir
            )
        )
        values = {"url": self.url + "/", "name": "Stashbook", "api_key": self.key}
        for changes, error in [
            ({"url": "file:///example"}, "invalid_url"),
            ({"url": self.url + "/wrong"}, "invalid_response"),
            ({"api_key": "sb_" + "x" * 43}, "invalid_auth"),
        ]:
            result = await self.flow.async_configure(form["flow_id"], {**values, **changes})
            self.assertEqual(result["errors"]["base"], error)
        self.paths.clear()
        result = await self.flow.async_configure(form["flow_id"], values)
        self.assertEqual(result["type"], "create_entry")
        entry = result["result"]
        await self.hass.async_block_till_done()
        self.assertEqual(entry.state, config_entries.ConfigEntryState.LOADED)
        self.assertEqual(self.states(entry), {"total_mg": "0.0", "coverage_days": "unknown"})
        registry = entity_registry.async_get(self.hass)
        optional = {
            entity.unique_id.removeprefix(entry.unique_id + "_"): entity
            for entity in entity_registry.async_entries_for_config_entry(registry, entry.entry_id)
            if entity.disabled
        }
        self.assertEqual(set(optional), {"low_stock_count", "low_stock", "low_coverage", "empty"})
        for entity in optional.values():
            self.assertEqual(entity.disabled_by, entity_registry.RegistryEntryDisabler.INTEGRATION)
            self.assertIsNone(self.hass.states.get(entity.entity_id))
        # Explicit choices must survive reloads, including existing installations.
        for entity in optional.values():
            registry.async_update_entity(entity.entity_id, disabled_by=None)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        await self.hass.async_block_till_done()
        self.assertEqual(
            self.states(entry),
            {
                "total_mg": "0.0",
                "coverage_days": "unknown",
                "low_stock_count": "0",
                "low_stock": "off",
                "low_coverage": "off",
                "empty": "on",
            },
        )
        duplicate = await self.flow.async_init("stashbook", context={"source": "user"}, data=values)
        self.assertEqual(duplicate["reason"], "already_configured")
        # Reconfiguration must not merge a second profile into an existing history.
        with self.db as db:
            db.execute("UPDATE api_profile SET public_id=?", ("a" * 32,))
        mismatch = await self.flow.async_init(
            "stashbook",
            context={"source": "reconfigure", "entry_id": entry.entry_id},
            data={"api_key": self.key, "url": self.url},
        )
        self.assertEqual(mismatch["reason"], "wrong_profile")
        with self.db as db:
            db.execute("UPDATE api_profile SET public_id=?", (entry.unique_id,))
        today = date.today().isoformat()
        with self.db as db:
            db.execute("INSERT INTO strain(name) VALUES('Private')")
            db.execute(
                "INSERT INTO purchase(strain_id,amount_mg,price_cents,shop,purchased_on) "
                "VALUES(1,1250,0,'',?)",
                (today,),
            )
            db.execute(
                "INSERT INTO deduction(purchase_id,amount_mg,reason,deducted_on) "
                "VALUES(1,500,'consumption',?)",
                (today,),
            )
            db.execute(
                "INSERT INTO preferences(id,currency,weight_unit,language,coverage_days,stats_period,"
                "revision,warning_mg,warning_days) VALUES(1,'EUR','g','de',7,'30',1,750,1)"
            )
        coordinator = entry.runtime_data
        self.assertEqual(coordinator.update_interval.total_seconds(), 60)
        n = len(self.paths)
        await coordinator.async_refresh()
        self.assertEqual(len(self.paths), n + 1)
        expected = {
            "total_mg": "0.75",
            "coverage_days": "1",
            "low_stock_count": "1",
            "low_stock": "on",
            "low_coverage": "on",
            "empty": "off",
        }
        self.assertEqual(self.states(entry), expected)
        self.offline = True
        await coordinator.async_refresh()
        self.assertEqual(set(self.states(entry).values()), {"unavailable"})
        self.offline = False
        await coordinator.async_refresh()
        self.assertEqual(self.states(entry), expected)
        new_key = self.issue("Replacement")
        with self.db as db:
            db.execute("DELETE FROM api_key WHERE name='First'")
        await coordinator.async_refresh()
        await self.hass.async_block_till_done()
        (reauth,) = self.flow.async_progress_by_handler("stashbook")
        result = await self.flow.async_configure(reauth["flow_id"], {"api_key": new_key})
        self.assertEqual(result["reason"], "reauth_successful")
        await self.hass.async_block_till_done()
        self.assertEqual(self.states(entry), expected)
        self.assertEqual(set(self.paths), {"/api/v1/status"})
        self.assertTrue(await self.hass.config_entries.async_unload(entry.entry_id))


if __name__ == "__main__":
    unittest.main()
