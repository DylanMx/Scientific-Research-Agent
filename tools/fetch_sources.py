"""Explicit opt-in downloads to a fresh directory. Use file hashes before loading."""

import argparse
import hashlib
import json
import pathlib
import httpx


def main():
    a = argparse.ArgumentParser()
    a.add_argument("target", type=pathlib.Path)
    a.add_argument("--download", action="store_true")
    a.add_argument("--papers", action="store_true")
    ns = a.parse_args()
    lock = json.loads(pathlib.Path("configs/bge.lock.json").read_text())
    base = f"https://huggingface.co/{lock['publisher_repo']}/resolve/{lock['publisher_revision']}/"
    items = [(k, base + k, v["sha256"]) for k, v in lock["files"].items()]
    if ns.papers:
        items = [
            (v["doc"] + ".pdf", v["url"], v["sha"])
            for v in json.loads(
                pathlib.Path("data/corpus_manifest.json").read_text(encoding="utf8")
            )
            if v["origin"] == "PUBLIC_SOURCE"
        ]
    if ns.download:
        ns.target.mkdir(exist_ok=False, parents=True)
    for name, url, expected in items:
        target = ns.target / name
        if ns.download:
            with httpx.Client(
                timeout=90, follow_redirects=True, trust_env=False
            ) as client:
                response = client.get(url)
                response.raise_for_status()
                raw = response.content
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError("SOURCE_MISMATCH " + name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as f:
                f.write(raw)
        if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError("HASH " + name)
        print(name, expected)


if __name__ == "__main__":
    main()
