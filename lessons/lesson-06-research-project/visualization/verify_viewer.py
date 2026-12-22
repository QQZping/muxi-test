#!/usr/bin/env python3
"""Render lesson-6 viewer, exercise controls, and save browser screenshots."""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(sys.argv[1]).resolve()  # submission root containing design_interactive.html & visualization/
OUT = ROOT / "screenshots"; OUT.mkdir(exist_ok=True)
CANDIDATES = json.loads((ROOT / "visualization/selected_candidates.json").read_text())
chrome = next((Path.home() / ".cache/ms-playwright").glob("chromium-*/chrome-linux64/chrome"))
report = {"browser": "Chromium (Playwright, SwiftShader WebGL)", "html": "design_interactive.html",
          "external_requests": [], "errors": [], "candidates": []}
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=str(chrome), headless=True,
        args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl",
              "--ignore-gpu-blocklist", "--disable-dev-shm-usage"])
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: report["errors"].append(str(e)))
    page.on("console", lambda m: report["errors"].append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: report["external_requests"].append(r.url)
            if not r.url.startswith(("file://", "data:", "blob:")) else None)
    page.goto((ROOT / "design_interactive.html").as_uri(), wait_until="load")
    page.wait_for_function("window.__viewerReady === true", timeout=30000)
    report["candidate_count"] = page.evaluate("window.__candidateCount")
    report["canvas_count"] = page.locator("canvas").count()
    for i, cid in enumerate(CANDIDATES):
        if i:
            page.select_option("#candidate", cid); page.wait_for_timeout(900)
        report["candidates"].append({
            "id": page.evaluate("window.__currentCandidate()"),
            "metrics": page.locator("#metrics").inner_text(),
            "sequence_length": len(page.locator("#sequence").inner_text()),
            "selected": page.locator("#candidate").input_value(),
        })
        page.screenshot(path=str(OUT / f"{cid}_interactive.png"), full_page=True)
        if i == 0:
            page.click("#right"); page.click("#right"); page.click("#zin"); page.click("#zout"); page.click("#zin")
            page.wait_for_timeout(500)
            before = page.locator("#chains .chain").first.get_attribute("class")
            page.locator("#chains .chain").first.click(); page.wait_for_timeout(400)
            after = page.locator("#chains .chain").first.get_attribute("class")
            report["chain_A_toggle"] = {"before": before, "after": after}
            page.locator("#chains .chain").first.click(); page.wait_for_timeout(400)
            page.select_option("#rep", "stick"); page.wait_for_timeout(500)
            report["representation_after_switch"] = page.locator("#rep").input_value()
            page.click("#reset"); page.select_option("#rep", "cartoon"); page.wait_for_timeout(600)
            page.screenshot(path=str(OUT / f"{cid}_rotated_interact.png"), full_page=True)
    browser.close()
(ROOT / "logs").mkdir(exist_ok=True)
(ROOT / "logs/browser_verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps({k:v for k,v in report.items() if k!='candidates'}, ensure_ascii=False, indent=2))
assert report["candidate_count"] == 3 and report["canvas_count"] == 1
assert not report["errors"] and not report["external_requests"]
assert [c["selected"] for c in report["candidates"]] == CANDIDATES
assert report["chain_A_toggle"]["before"] != report["chain_A_toggle"]["after"]
assert report["representation_after_switch"] == "stick"
print("VIEWER CHECKS PASSED")
