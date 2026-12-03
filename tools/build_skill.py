"""Build the zip that users upload as a Claude skill: dist/ai-guided-literature-review.zip.

The zip holds one top folder with SKILL.md at its root, plus what the skill needs to run. Tests,
development files, keys and reviews are left out.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "ai-guided-literature-review"
INCLUDE = ["SKILL.md", "RULES.md", "README.md", "README.pt-BR.md", "LICENSE", "prompts", "scripts"]


def main() -> None:
    out = ROOT / "dist" / f"{NAME}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for item in INCLUDE:
            path = ROOT / item
            files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
            for f in files:
                if "__pycache__" in f.parts or f.suffix == ".pyc" or f.name.endswith(".env"):
                    continue
                z.write(f, f"{NAME}/{f.relative_to(ROOT).as_posix()}")
    print(out)


if __name__ == "__main__":
    main()
