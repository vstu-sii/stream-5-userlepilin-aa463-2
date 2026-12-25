"""Local Compose acceptance test, isolated browser context, real dev images only."""
import argparse
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:" + str(int(os.getenv("PLANTRACE_PORT", "8874")))
FOLDER = Path("docs/quality/golden-dataset")
QUERY = """
import json,sqlite3,sys
with sqlite3.connect("file:/journal/plantrace.sqlite3?mode=ro",uri=True) as db:
    row=db.execute("SELECT model,status,elapsed_ms FROM run WHERE id=?", (sys.argv[1],)).fetchone()
    reasons=db.execute("SELECT description FROM reason WHERE run_id=? ORDER BY position", (sys.argv[1],))
    print(json.dumps([row, [r[0] for r in reasons]]))
"""


def verify(page, photo):
    with page.expect_response(BASE + "/v1/plans") as response:
        page.locator("#file").set_input_files(FOLDER / photo["file"])
    assert response.value.status == 200
    expect(page.locator("#file")).to_be_enabled()
    expect(page.locator("#result")).to_be_visible()
    tid = page.locator("#run").inner_text().split()[-1]
    assert re.fullmatch(r"[a-f0-9]{32}", tid)
    cmd = ["docker", "compose", "exec", "-T", "journal", "python", "-c", QUERY, tid]
    stored, reasons = json.loads(subprocess.check_output(cmd))
    model, status, elapsed_ms = stored
    labels = {"review":"Нужна проверка", "ok":"Контур устойчив", "retake":"Переснимите лист"}
    expect(page.locator("#status")).to_contain_text(labels[status])
    expect(page.locator("#reason")).to_have_text(". ".join(reasons))
    assert reasons
    image = page.locator("#image")
    expect(image).to_have_attribute("src", re.compile("^data:image/png"))
    page.locator("#toggle").click()
    expect(image).to_have_attribute("src", re.compile("^blob:"))
    page.locator("#toggle").click()
    expect(image).to_have_attribute("src", re.compile("^data:image/png"))
    links = page.locator("#downloads a")
    if photo["expected"] == "retake":
        expect(links).to_have_count(0)
        expect(page.locator("#status")).to_contain_text("Переснимите")
        assert status == "retake"
    else:
        expect(links).to_have_count(3)
        with page.expect_download() as downloaded:
            links.get_by_text("plan.svg", exact=True).click()
        assert ElementTree.parse(downloaded.value.path()).getroot().tag.endswith("}svg")
    return dict(uc=photo["uc"], photo=photo["id"], trace_id=tid, expected=photo["expected"],
                actual=status, matches=status == photo["expected"],
                model=model, elapsed_ms=elapsed_ms, svg=links.count() > 0,
                toggle_checked=True, sqlite_checked=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    dev = {r["id"]: r for r in json.loads((FOLDER / "cases.json").read_text()) if r["split"] == "dev"}
    with sync_playwright() as pw:
        with pw.chromium.launch(headless=True, channel=os.getenv("PT_BROWSER_CHANNEL")) as browser:
            page = browser.new_page(accept_downloads=True)
            page.route("**/*", lambda route: route.continue_() if
                       route.request.url.startswith(BASE + "/") else route.abort())
            page.goto(BASE)
            cases = [verify(page, dev[k]) for k in ("PT-002", "PT-015", "PT-014", "PT-002")]
            assert len(set(c["trace_id"] for c in cases)) == len(cases)
            result = dict(utc=datetime.now(timezone.utc).isoformat(), chromium=browser.version,
                          environment="local compose", cases=cases)
    spans = subprocess.check_output(["docker", "compose", "logs", "--no-log-prefix", "plantrace"], text=True)
    ids = {c["trace_id"] for c in cases}
    result["spans"] = [json.loads(line) for line in spans.splitlines() if line.startswith('{"trace_id":')
                       and json.loads(line)["trace_id"] in ids]
    for case in cases:
        actual = [(s["span"], s["outcome"]) for s in result["spans"] if s["trace_id"] == case["trace_id"]]
        assert actual == [("engine.analyze", case["actual"]), ("journal.record", "stored")], actual
        print(case["photo"], case["expected"], case["actual"], "UI / DB / trace OK")
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
