"""Build lostfound_matcher.zip next to this project (or in the parent folder).

Excludes virtualenvs, caches, user-submitted reports, and the audit log.
Run from the project root:  python package.py
"""
import os
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(ROOT), "lostfound_matcher.zip")
INNER = os.path.basename(ROOT)

SKIP_DIR_NAMES = {
    "venv", ".venv", "__pycache__", ".pytest_cache", ".git", ".streamlit",
    ".cursor", "node_modules",
}
SKIP_FILE_NAMES = {
    "lostfound_matcher.zip",
    "audit_log.jsonl",
    "user_reports.csv",
    "sessions.json",
    "users.json",
}
SKIP_SUFFIXES = (".pyc", ".pyo")


def include(rel_path):
    parts = rel_path.replace("\\", "/").split("/")
    if any(p in SKIP_DIR_NAMES for p in parts):
        return False
    name = parts[-1]
    if name in SKIP_FILE_NAMES:
        return False
    if name.endswith(SKIP_SUFFIXES):
        return False
    return True


def main():
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIR_NAMES]
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, ROOT)
            if include(rel):
                files.append((full, os.path.join(INNER, rel).replace("\\", "/")))
    files.sort(key=lambda x: x[1])
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for full, arc in files:
            zf.write(full, arc)
    names = [n for n in zipfile.ZipFile(OUT).namelist()]
    banned = [n for n in names if "/venv/" in n or n.endswith("user_reports.csv") or n.endswith("audit_log.jsonl")]
    print(f"Wrote {OUT}")
    print(f"{len(names)} files")
    if banned:
        raise SystemExit("zip contains excluded paths: " + ", ".join(banned[:10]))


if __name__ == "__main__":
    main()
