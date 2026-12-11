"""Prüft, ob die gemeinsame Umgebung die requirements.txt der Heise-Gruppe erfüllt.

Heise ist kein installierbares Paket; seine Abhängigkeiten stehen deshalb zusätzlich in
pyproject.toml. Dieser Check (läuft im Image-Build) meldet Abweichungen, sobald die
Gruppe ihre requirements.txt ändert. Lokale Versionssuffixe (z. B. torch `+cpu`) werden
ignoriert.

Aufruf: python scripts/check_heise_requirements.py <pfad/zur/requirements.txt>
"""

from __future__ import annotations

import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from packaging.requirements import Requirement
from packaging.version import Version


def check(path: Path) -> list[str]:
    problems = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        requirement = Requirement(line)
        try:
            installed = Version(version(requirement.name))
        except PackageNotFoundError:
            problems.append(f"{requirement.name}: nicht installiert (gefordert {requirement.specifier})")
            continue
        public = Version(installed.public)
        if not requirement.specifier.contains(public, prereleases=True):
            problems.append(f"{requirement.name}: installiert {installed}, gefordert {requirement.specifier}")
    return problems


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    problems = check(Path(sys.argv[1]))
    for problem in problems:
        print(f"Heise-Requirement verletzt: {problem}", file=sys.stderr)
    if problems:
        print("-> pyproject.toml/uv.lock an requirements.txt angleichen (oder umgekehrt).", file=sys.stderr)
        return 1
    print("Heise-Requirements erfüllt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
