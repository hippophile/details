import asyncio, shutil, subprocess, sys

import pytest

from conftest import client_for
from details.app import create_app
from details.settings import REPO_ROOT


def test_library_page_served(mk_settings):
    async def go():
        async with client_for(create_app(mk_settings())) as c:
            r = await c.get("/library")
            assert r.status == 200
            t = await r.text()
            for needle in ('id="q"', 'type="file"', "<table", 'id="trashToggle"', 'aria-live="polite"',
                           "/library/status.js", "/library/rows.js", "/library/library.js", 'id="nav"', 'href="/record"'):
                assert needle in t, needle
            for gone in ("<th", "Size", "Runs"):                    # library-search-rows: two-line rows, no columns
                assert gone not in t, gone
            r = await c.get("/library/library.js")
            assert r.status == 200
            js = await r.text()
            for needle in ("textContent", "confirm", "series", "datalist"):
                assert needle in js, needle
            st = await (await c.get("/library/status.js")).text()          # row content: title link, hit link
            assert "/analyse?rec=" in st and "&t=" in st and "innerHTML" not in st
            rw = await (await c.get("/library/rows.js")).text()            # row DOM: built and updated here
            assert "el(\"audio\"" in rw and "rowView" in rw and "textContent" in rw and "innerHTML" not in rw
            assert "innerHTML" not in js  # titles must render as text only
            assert "LibraryRows" in js and "fmtSize" not in js and '"Analyse"' not in js and "people" not in js
    asyncio.run(go())


def test_node_library_unit_tests():
    node = shutil.which("node")
    if not node:
        sys.__stderr__.write("\nSKIP: node not found (library JS tests not run)\n")
        pytest.skip("node not found")
    r = subprocess.run([node, "--test", str(REPO_ROOT / "tests" / "js" / "library.test.mjs")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-500:]
