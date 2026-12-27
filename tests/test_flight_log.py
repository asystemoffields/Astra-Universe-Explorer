"""Offline browser regressions. Install playwright and its Chromium browser first."""
from pathlib import Path
import unittest

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1] / "."
URL = "https://test.invalid/index.html"


class FlightLog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.context = self.browser.new_context(service_workers="block")
        self.addCleanup(self.context.close)
        self.context.set_default_timeout(15000)
        self.context.route("**/*", self.route)

    def route(self, route):
        url = route.request.url
        if url.startswith("https://test.invalid/"):
            path = ROOT / url.removeprefix("https://test.invalid/").split("?")[0]
            if path.is_file() and path.resolve().is_relative_to(ROOT.resolve()):
                return route.fulfill(path=path)
        route.abort()

    def open_page(self):
        page = self.context.new_page()
        page.goto(URL)
        return page

    def save(self, page):
        page.keyboard.press("b")
        return page.evaluate("JSON.parse(localStorage.getItem('cv.deep.bookmarks')).at(-1)")

    def restore_first(self, page):
        page.locator("#logBtn").click()
        page.locator("[data-restore]").first.click()
        return page.locator(".mode-tab.active").get_attribute("data-mode")

    def test_strafed_position_survives_reload_and_does_not_drift(self):
        page = self.open_page()
        page.locator('[data-mode="flight"]').click()
        initial = self.save(page)
        page.keyboard.down("d")
        page.wait_for_timeout(700)
        page.keyboard.up("d")
        moved = self.save(page)
        self.assertEqual(moved["mode"], "flight")
        self.assertNotEqual(initial["freePos"], moved["freePos"])
        records = page.evaluate("JSON.parse(localStorage.getItem('cv.deep.bookmarks'))")
        self.assertEqual(records[0], initial)
        page.evaluate("v => localStorage.setItem('cv.deep.bookmarks', JSON.stringify([v]))", moved)
        page.reload()
        self.assertEqual(self.restore_first(page), "flight")
        self.assertTrue(page.locator("#flightHud").is_visible())
        page.wait_for_timeout(500)
        restored = self.save(page)
        for key in ("freePos", "id", "yaw", "pitch", "mode"):
            self.assertEqual(restored[key], moved[key], key)

    def test_legacy_or_damaged_coordinates_fall_back_to_orbit(self):
        page = self.open_page()
        old = self.save(page)
        old.pop("mode", None)
        for record in (old, {**old, "mode": "flight", "freePos": [1, 2, None]}):
            page.evaluate("v => localStorage.setItem('cv.deep.bookmarks', JSON.stringify([v]))", record)
            page.reload()
            page.locator('[data-mode="flight"]').click()
            self.assertEqual(self.restore_first(page), "orbit")


if __name__ == "__main__":
    unittest.main(verbosity=2)
