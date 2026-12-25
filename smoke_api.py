"""Check the local Compose contract on real pilot inputs, without scoring accuracy."""

import base64
import json
import os
import urllib.request
from xml.etree import ElementTree

from examples import photo
from plantrace.engine import VERSION

URL = "http://127.0.0.1:" + str(int(os.getenv("PLANTRACE_PORT", "8874")))


def main():
    with urllib.request.urlopen(URL + "/health", timeout=5) as response:
        info = json.load(response)
    assert info["ready"] and info["model"] == VERSION, info
    ids = set()
    for key, retake in (("PT-002", False), ("PT-015", False), ("PT-014", True)):
        req = urllib.request.Request(
            URL + "/v1/plans", data=photo(key), headers={"Content-Type": "image/webp"}
        )
        with urllib.request.urlopen(req, timeout=15) as response:
            assert response.status == 200
            data = json.load(response)
        report, files = data["report"], data["files"]
        assert report["model"] == VERSION and report["fallback"] is False
        assert data["id"] and data["id"] not in ids
        ids.add(data["id"])
        expected = {"mask.png", "overlay.png"}
        if retake:
            assert report["status"] == "retake" and not report["contour"]
        else:
            assert report["status"] in ("ok", "review") and report["contour"]
            expected.add("plan.svg")
            ElementTree.fromstring(base64.b64decode(files["plan.svg"], validate=True))
        assert set(files) == expected
        print(key, report["status"], sorted(files))


if __name__ == "__main__":
    main()
