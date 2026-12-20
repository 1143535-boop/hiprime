from __future__ import annotations
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

VALID_CLAIM_STATES = {"PROPOSED", "TESTING", "PROVED", "REFUTED", "BLOCKED", "DEPRECATED"}
VALID_DECISION_STATES = {"CANONICAL", "SUPERSEDED", "DEPRECATED", "PROVISIONAL"}
REQUIRED = (
    "CANON/CURRENT_STATE.json",
    "CANON/REVISION_LOG.jsonl",
    "CANON/DECISIONS.jsonl",
    "CANON/CLAIMS.jsonl",
    "CANON/OPEN_BLOCKERS.json",
    "CANON/CANON.md",
    "CANON/HANDOFF_PROMPT.md",
    "CANON/SAVE_PROMPT.md",
    "ROADMAP_COMPILER_CORE_R1_R4.md",
)
MANIFEST_EXCLUDE = {"CANON/MANIFEST.json", "CANON/audit.json"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue
        item = json.loads(raw)
        if not isinstance(item, dict):
            raise ValueError(f"{path}:{line_no}: JSONL row must be an object")
        rows.append(item)
    return rows


def _iter_files(root: Path) -> Iterable[Path]:
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        # REV90: a git checkout's .git/ metadata is not distribution content (install from a clone).
        if rel in MANIFEST_EXCLUDE or ".git" in p.relative_to(root).parts or "__pycache__" in p.parts or ".pytest_cache" in p.parts or rel.endswith(".pyc"):
            continue
        yield p


def build_manifest(root: Path) -> dict[str, Any]:
    state = json.loads((root / "CANON/CURRENT_STATE.json").read_text(encoding="utf-8"))
    files = []
    for p in _iter_files(root):
        rel = p.relative_to(root).as_posix()
        files.append({"path": rel, "sha256": sha256_file(p), "bytes": p.stat().st_size})
    return {
        "schema": "LANGUAGE_PROJECT_CANON_MANIFEST_V1",
        "canon_revision": int(state["canon_revision"]),
        "hash_algorithm": "sha256",
        "excluded_self_referential_files": sorted(MANIFEST_EXCLUDE),
        "files": files,
    }


def write_manifest(root: Path) -> dict[str, Any]:
    manifest = build_manifest(root)
    out = root / "CANON/MANIFEST.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def verify_manifest(root: Path) -> tuple[bool, list[str]]:
    import re
    from pathlib import PurePosixPath, PureWindowsPath

    problems: list[str] = []
    expected_paths: set[str] = set()
    try:
        root = root.resolve(strict=True)
        for rel in ("CANON/MANIFEST.json", "CANON/CURRENT_STATE.json"):
            fp = root / rel
            if any(part.is_symlink() for part in (fp, fp.parent)) or not fp.is_file():
                return False, [f"invalid_control_file:{rel}"]
        m = json.loads((root / "CANON/MANIFEST.json").read_text(encoding="utf-8"), object_pairs_hook=_strict_object)
        state = json.loads((root / "CANON/CURRENT_STATE.json").read_text(encoding="utf-8"), object_pairs_hook=_strict_object)
        if not isinstance(m, dict) or not isinstance(state, dict):
            return False, ["invalid_manifest_or_state_object"]
        if m.get("schema") != "LANGUAGE_PROJECT_CANON_MANIFEST_V1":
            problems.append("invalid_schema")
        if m.get("hash_algorithm") != "sha256":
            problems.append("invalid_hash_algorithm")
        rev = m.get("canon_revision")
        if type(rev) is not int or rev < 1 or type(state.get("canon_revision")) is not int or rev != state["canon_revision"]:
            problems.append("revision_mismatch")
        if m.get("excluded_self_referential_files") != sorted(MANIFEST_EXCLUDE):
            problems.append("invalid_exclusions")
        rows = m.get("files")
        if not isinstance(rows, list):
            return False, problems + ["invalid_files_array"]
        for row in rows:
            if not isinstance(row, dict):
                problems.append("invalid_file_row")
                continue
            rel = row.get("path")
            if (not isinstance(rel, str) or not rel or "\\" in rel or ":" in rel
                    or any(ord(c) < 32 for c in rel) or PurePosixPath(rel).is_absolute()
                    or PureWindowsPath(rel).drive or any(x in ("", ".", "..") for x in rel.split("/"))
                    or rel in MANIFEST_EXCLUDE):
                problems.append(f"invalid_path:{rel!r}")
                continue
            if rel in expected_paths:
                problems.append(f"duplicate_path:{rel}")
                continue
            expected_paths.add(rel)
            digest, size = row.get("sha256"), row.get("bytes")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest) or type(size) is not int or size < 0:
                problems.append(f"invalid_file_metadata:{rel}")
                continue
            fp = root / rel
            if any(x.is_symlink() for x in (fp, *fp.parents) if x != root and root in x.parents):
                problems.append(f"symlink:{rel}")
                continue
            if not fp.is_file():
                problems.append(f"missing:{rel}")
                continue
            if sha256_file(fp) != digest:
                problems.append(f"hash_mismatch:{rel}")
            if fp.stat().st_size != size:
                problems.append(f"size_mismatch:{rel}")
        for fp in root.rglob("*"):
            if fp.is_symlink():
                problems.append(f"symlink:{fp.relative_to(root).as_posix()}")
        actual_paths = {fp.relative_to(root).as_posix() for fp in _iter_files(root)}
        problems.extend(f"unmanifested:{rel}" for rel in sorted(actual_paths - expected_paths))
        problems.extend(f"manifest_only:{rel}" for rel in sorted(expected_paths - actual_paths))
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        problems.append(f"manifest_read_error:{type(exc).__name__}:{exc}")
    return not problems, problems


def structural_checks(root: Path) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    checks["required_files"] = all((root / rel).is_file() for rel in REQUIRED)
    try:
        state = json.loads((root / "CANON/CURRENT_STATE.json").read_text(encoding="utf-8"))
        blockers = json.loads((root / "CANON/OPEN_BLOCKERS.json").read_text(encoding="utf-8"))
        revisions = read_jsonl(root / "CANON/REVISION_LOG.jsonl")
        decisions = read_jsonl(root / "CANON/DECISIONS.jsonl")
        claims = read_jsonl(root / "CANON/CLAIMS.jsonl")
        checks["parseable_state"] = True
    except Exception as exc:
        checks["parseable_state"] = False
        checks["parse_error"] = repr(exc)
        return checks

    rev = int(state.get("canon_revision", -1))
    checks["revision_positive"] = rev >= 1
    # Preserve the exact historical REV54 continuation without allowing new duplicates.
    historical_continuation = "6674d39ad841f80cf16f8d7ea3b1f6cb8a918732ee692eadf0ef270737ab6e1b"
    revision_numbers = []
    continuation_seen = False
    for entry in revisions:
        number = int(entry.get("revision", -1))
        fingerprint = hashlib.sha256(json.dumps(entry, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if (not continuation_seen and revision_numbers and revision_numbers[-1] == 54
                and number == 54 and fingerprint == historical_continuation):
            continuation_seen = True
            continue
        revision_numbers.append(number)
    checks["revision_log_monotonic"] = bool(revision_numbers) and revision_numbers == sorted(set(revision_numbers)) and revision_numbers[-1] == rev
    checks["revision_consistent"] = int(blockers.get("canon_revision", -2)) == rev and all(int(x.get("revision", -3)) <= rev for x in decisions + claims)
    all_ids = [x.get("id") for x in decisions + claims]
    checks["stable_unique_ids"] = all(isinstance(x, str) and x for x in all_ids) and len(all_ids) == len(set(all_ids))
    decision_ids = {x.get("id") for x in decisions}
    checks["supersedes_resolves"] = all(x.get("supersedes") in decision_ids for x in decisions if x.get("supersedes") is not None)
    checks["claim_states_valid"] = all(x.get("status") in VALID_CLAIM_STATES for x in claims)
    checks["decision_states_valid"] = all(x.get("status") in VALID_DECISION_STATES for x in decisions)
    continuity = state.get("continuity_policy", {})
    checks["chat_independent"] = continuity.get("chat_history_required") is False and continuity.get("memory_required") is False
    prime = state.get("prime_policy", {})
    checks["prime_read_only"] = prime.get("mode") == "READ_ONLY_REFERENCE" and prime.get("prime_modified") is False
    checks["next_task_present"] = isinstance(state.get("next_primary_task"), str) and bool(state["next_primary_task"].strip())
    checks["authority_order_present"] = isinstance(state.get("authority_order"), list) and len(state["authority_order"]) >= 4
    save_prompt = (root / "CANON/SAVE_PROMPT.md").read_text(encoding="utf-8")
    handoff_prompt = (root / "CANON/HANDOFF_PROMPT.md").read_text(encoding="utf-8")
    checks["save_prompt_enforces_append_only"] = "REVISION_LOG.jsonl" in save_prompt and "DECISIONS.jsonl" in save_prompt and "CLAIMS.jsonl" in save_prompt and "supersedes" in save_prompt and "ровно на 1" in save_prompt
    checks["handoff_prompt_has_read_order"] = "CURRENT_STATE.json" in handoff_prompt and "REVISION_LOG.jsonl" in handoff_prompt and "DECISIONS.jsonl" in handoff_prompt and "OPEN_BLOCKERS.json" in handoff_prompt
    manifest_ok, manifest_problems = verify_manifest(root)
    checks["manifest_integrity"] = manifest_ok
    checks["manifest_problems"] = manifest_problems
    return checks
