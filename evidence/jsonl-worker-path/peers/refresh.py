"""Refresh published release tags and revision-pinned documentation in a local working directory."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def fetch(pair):
    key, url = pair
    path = folder / key
    args = ["curl", "-q", "-fsSL", "--max-time", "18", "--retry", "2", "--proto", "=https",
            "--proto-redir", "=https", "-o", path, "-w", "%{http_code} %{url_effective}", url]
    p = subprocess.run(args, capture_output=True, text=True)
    status, _, target = p.stdout.partition(" ")
    # Release assets may redirect to short-lived signed URLs.
    target = target.partition("?")[0]
    record = dict(url=url, status=status, resolved=target, observed_utc=datetime.now(timezone.utc).isoformat())
    if p.returncode:
        record.update(error=p.stderr[:130], exit=p.returncode)
    else:
        data = path.read_bytes()
        record.update(sha256=hashlib.sha256(data).hexdigest(), size=len(data))
    return key, record


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True, parents=True)
    data = json.loads(Path(sys.argv[2]).read_bytes())
    items = data["programs"] | data["excluded"]
    targets = {"checksums": items["rjaq"]["formula"]["checksums_url"]}
    for name, info in items.items():
        targets[name + ".release"] = info["latest_check"]["url"]
        link = info["documentation"] if name != "jsonl-cli" else data["supplementary"][name]["url"]
        link = link.split("#")[0].replace("github.com/", "raw.githubusercontent.com/").replace("/blob/", "/")
        targets[name + ".docs"] = link
    with ThreadPoolExecutor(4) as pool:
        results = dict(pool.map(fetch, targets.items()))
    for name, info in items.items():
        release = results[name + ".release"]
        body = folder / (name + ".release")
        match = release["status"] == "200" and "exit" not in release
        if match and "registry.npmjs.org" in release["url"]:
            version = json.loads(body.read_bytes())
            match = (version["version"] == info["tag"] and version["dist"]["integrity"] == info["integrity"]
                     and version["dist"]["tarball"] == info["url"])
            release["tag"] = version["version"]
        elif name == "jsonl-cli":
            match = match and b"any releases here" in body.read_bytes()
        else:
            match = match and release["resolved"] == info["release"]
        release["match"] = match
        doc = results[name + ".docs"]
        if doc["status"] == "200" and "exit" not in doc:
            content = (folder / (name + ".docs")).read_bytes()
            doc["blob"] = hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
            doc["match"] = doc["blob"] == info.get("blob", data["supplementary"].get(name, {}).get("blob"))
    results["checksums"]["match"] = (results["checksums"].get("sha256") ==
                                    items["rjaq"]["formula"]["checksums_sha256"])
    print(json.dumps(results, indent=2, sort_keys=True))
