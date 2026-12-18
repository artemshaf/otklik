"""Export reviewed project files only, without local state or Git history."""

from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
dist = root / "dist"
dist.mkdir(exist_ok=True)
patterns = """
.dockerignore .gitattributes .gitignore .github/workflows/*.yml Dockerfile
README.md NOTICE.txt AGENTS.md START-HERE.md Start.command Start.bat
docs/desktop-release.md docs/hhapi/openapi.yml docs/resume_template.md docs/ui.md
examples/systemd/.config/systemd/user/hh-* hh-applicant-tool-logo.xcf
panel.html panel.js panel.py panel.css pyproject.toml pytest.ini pyrightconfig.json ruff.toml uv.lock
scripts/build-mac.sh scripts/build-windows.py scripts/desktop_assets.py scripts/check-release.py
scripts/source-archive.py scripts/launcher.c scripts/lib/accounts.sh scripts/lib/ai-apply.sh
src/hh_applicant_tool/**/*.py templates/profile.env tests/test_*.py
"""
with ZipFile(dist / "Otklik-source.zip", "w", ZIP_DEFLATED) as z:
    for pattern in patterns.split():
        paths = sorted(root.glob(pattern))
        if not paths:
            raise FileNotFoundError(pattern)
        for path in paths:
            if not path.is_file() or path.is_symlink():
                raise ValueError(path)
            z.write(path, "Otklik-source/" + path.relative_to(root).as_posix())
