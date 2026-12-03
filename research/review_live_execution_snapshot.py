"""Hash-verified, read-only review of tablet forward studies, never the bot."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research import g1_entry_comparison as entry
from research import review_g1_exit_shadow as exits
from research import review_execution_shadow as execution

FILES = (".price_target_state.json", ".execution_shadow_state.json")
PROTOCOLS = ("G1_ENTRY_COMPARISON_PROTOCOL.md", "EXECUTION_SHADOW_PROTOCOL.md",
             "PREREG_G1_EXIT_SHADOW_2026-11-02.md")


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf-8")


def freeze(source, dest):
    source, dest = source.resolve(), dest.resolve()
    if source == dest or dest.is_relative_to(source):
        raise ValueError("snapshot_must_be_outside_source")
    raw_manifest = (source/"backup_manifest.json").read_bytes()
    manifest = json.loads(raw_manifest)
    evidence = []
    dest.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        path = source/name
        if path.is_symlink() or path.resolve().parent != source:
            raise ValueError("unsafe_source")
        before = path.stat()
        raw = path.read_bytes()
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("source_changed")
        sha = hashlib.sha256(raw).hexdigest()
        expected = manifest["files"].get(name, {})
        if expected.get("bytes") != len(raw) or expected.get("sha256") != sha:
            raise ValueError("manifest_mismatch:"+name)
        target = dest/name
        if target.exists():
            if target.read_bytes() != raw:
                raise ValueError("snapshot_changed")
        else:
            with target.open("xb") as f:
                f.write(raw)
        evidence.append(dict(name=name, bytes=len(raw), sha256=sha))
    if (source/"backup_manifest.json").read_bytes() != raw_manifest:
        raise ValueError("manifest_changed")
    return dict(manifest_created_at_utc=manifest["created_at_utc"],
                manifest_sha256=hashlib.sha256(raw_manifest).hexdigest(), files=evidence,
                scope="two_allowlisted_forward_states_only", network_used=False)


def review(source, output):
    evidence = freeze(source, output/"input")
    # Do not pretend the unchanged backup is current tablet state.
    as_of = evidence["manifest_created_at_utc"]
    now = int(datetime.fromisoformat(as_of).timestamp()*1000)
    data = json.loads((output/"input"/FILES[0]).read_bytes())
    events = list(data["events"].values())
    g1 = entry.summarize(events, as_of=as_of)
    exit_report = exits.summarize([e.get("exit_shadow") for e in events if e.get("strategy") == "G1"])
    exe_data = json.loads((output/"input"/FILES[1]).read_bytes())
    exe = execution.summarize(exe_data, now_ms=now)
    g1_events = [e for e in events if e.get("strategy") == "G1"]
    inventory = dict(
        price_target_events_by_strategy=dict(Counter(e.get("strategy", "unknown") for e in events)),
        g1_configs=dict(Counter(e.get("config_version", "missing") for e in g1_events)),
        g1_measurements=dict(Counter(e.get("measurement_version", "missing") for e in g1_events)),
        g1_delivery_evidence=dict(Counter(e.get("delivery_evidence", "missing") for e in g1_events)),
        g1_with_entry_shadow=sum(bool(e.get("entry_shadow")) for e in g1_events),
        g1_with_exit_shadow=sum(bool(e.get("exit_shadow")) for e in g1_events),
        execution_data_reasons=dict(Counter(e.get("data_reason") or "none" for e in exe_data["events"].values())),
        execution_states=dict(Counter(e.get("status", "missing") for e in exe_data["events"].values())),
    )
    root = Path(__file__).parent
    code = (Path(__file__), Path(entry.__file__), Path(exits.__file__), Path(execution.__file__),
            root.parent/"g1_entry.py", root.parent/"execution_shadow.py")
    evidence["code_sha256"] = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in code}
    evidence["protocol_sha256"] = {n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in PROTOCOLS}
    for name, report in (("source_evidence", evidence), ("inventory", inventory),
                         ("g1_entry", g1), ("g1_exit", exit_report), ("execution", exe)):
        dump(output/(name+".json"), report)
    print(json.dumps(inventory, ensure_ascii=False, indent=2))
    print(entry.render_text(g1))
    print(exits.render_text(exit_report))
    print(f"S1/S3/G2: {exe['accepted_events']} events, {len(exe['cohorts'])} separate cohort-plan rows")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    review(a.source, a.output)


if __name__ == "__main__":
    main()
