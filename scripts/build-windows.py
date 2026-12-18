"""Build the portable Windows x64 distribution from macOS, Linux or Windows."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
build = ROOT / "build"
build.mkdir(exist_ok=True)
os.environ["PYTHONPATH"] = os.pathsep.join(map(str, (ROOT / "src", ROOT)))
subprocess.run([sys.executable, "scripts/desktop_assets.py"], check=True)
zig = shutil.which("zig") or str(build / "tooling/ziglang/zig")
(build / "icon.rc").write_text('1 ICON "Otklik.ico"\n')
subprocess.run(
    [
        zig,
        "cc",
        "-target",
        "x86_64-windows-gnu",
        "-Os",
        "-s",
        "-municode",
        "-Wl,--subsystem,windows",
        "scripts/launcher.c",
        "build/icon.rc",
        "-o",
        "build/Otklik.exe",
        "-luser32",
    ],
    check=True,
)
out = build / "windows" / "Otklik"
if out.exists():
    shutil.rmtree(out)
app = out / "app"
runtime = out / "runtime"
shutil.copytree(build / "seed", app)
shutil.copy(build / "Otklik.exe", out)
shutil.copy("NOTICE.txt", out)
(app / "templates").mkdir()
shutil.copy("templates/profile.env", app / "templates")
for f in ("panel.py", "panel.js", "panel.css", "panel.html"):
    shutil.copy(f, app)
(app / "portable.flag").touch()
(out / "Browser.cmd").write_bytes(
    b'@echo off\r\ncd /d "%~dp0"\r\nruntime\\python.exe -X utf8 app\\panel.py\r\npause\r\n'
)
archive = build / "python-win.zip"
if not archive.exists():
    urllib.request.urlretrieve(
        "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip",
        archive,
    )
if (
    hashlib.sha256(archive.read_bytes()).hexdigest()
    != "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"
):
    raise ValueError("Unexpected Python archive")
with ZipFile(archive) as z:
    z.extractall(runtime)
(runtime / "python313._pth").write_text(
    "python313.zip\n.\npackages\n../app\nimport site\n"
)
pip = [sys.executable, "-m", "pip"]
wheels = build / "wheels"
subprocess.run(
    pip + ["wheel", "--no-deps", "-w", str(wheels), "proxy_tools==0.1.0", "."],
    check=True,
)
# Cross-platform pip resolves platform markers on the build host. Explicitly
# include Windows-only pythonnet and its runtime dependencies here.
packages = """proxy_tools==0.1.0 pywebview==6.2.1 pythonnet==3.2.1
clr_loader==0.3.1 cffi==2.1.1 pycparser==3.12 bottle==0.13.5 typing_extensions==4.16.0
brotli==1.2.1 cryptography==50.0.2 pillow==12.3.0 platformdirs==4.16.0 requests==2.34.2
PySocks==1.7.1 tomli-w==1.2.0 charset_normalizer==3.5.3 idna==3.22 urllib3==2.8.1 certifi==2026.11.20"""
subprocess.run(
    pip
    + [
        "install",
        "--no-deps",
        "--no-compile",
        "--platform",
        "win_amd64",
        "--python-version",
        "3.13",
        "--implementation",
        "cp",
        "--abi",
        "cp313",
        "--only-binary=:all:",
        "--find-links",
        str(wheels),
        "--target",
        str(runtime / "packages"),
    ]
    + packages.split()
    + [str(next(wheels.glob("hh_applicant_tool-2.6.9-*.whl")))],
    check=True,
)
packages_dir = runtime / "packages"
for folder in ("bin", "Scripts"):
    if (packages_dir / folder).is_dir():
        shutil.rmtree(packages_dir / folder)
for file in packages_dir.glob("*.dist-info/direct_url.json"):
    file.unlink()
for src in Path("src/hh_applicant_tool").rglob("*.py"):
    if src.read_bytes() != (packages_dir / src.relative_to("src")).read_bytes():
        raise ValueError(f"Incorrect packaged source: {src}")
(ROOT / "dist").mkdir(exist_ok=True)
shutil.make_archive("dist/Otklik-Windows-x64", "zip", out.parent, out.name)
