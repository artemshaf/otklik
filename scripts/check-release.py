"""Check both desktop archives without executing them."""

from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

dist = Path("dist")
checksums = []
for system, base in (
    ("Windows-x64", "Otklik/app/"),
    ("macOS-arm64", "Otklik.app/Contents/Resources/"),
):
    path = dist / f"Otklik-{system}.zip"
    with ZipFile(path) as archive:
        if archive.testzip():
            raise ValueError(f"Corrupt ZIP: {path}")
        for name in archive.namelist():
            file = Path(name)
            if (
                file.name
                in {
                    "token.json",
                    "cookies.txt",
                    "letter.txt",
                    "config.toml",
                    "ai-context.json",
                    "candidate-context.txt",
                    "resume-contexts.json",
                    "account-summary.json",
                }
                or "transfer" in file.parts
            ):
                raise ValueError(f"Private data in {path}: {name}")
            if (
                file.name == "settings.env"
                and name != base + "profiles/personal/settings.env"
            ):
                raise ValueError(f"Unexpected profile: {name}")
        for item in [
            "panel.css",
            "panel.html",
            "panel.js",
            "templates/profile.env",
            "profiles/personal/settings.env",
        ]:
            local = "templates/profile.env" if item.endswith("settings.env") else item
            if archive.read(base + item) != Path(local).read_bytes():
                raise ValueError(f"Unexpected {item}")
        if system == "Windows-x64":
            for item in (
                "Otklik.exe",
                "runtime/pythonw.exe",
                "runtime/python.exe",
                "runtime/packages/webview/lib/runtimes/win-x64/native/WebView2Loader.dll",
            ):
                if not archive.read("Otklik/" + item).startswith(b"MZ"):
                    raise ValueError(item)
            for item in Path("src/hh_applicant_tool").rglob("*.py"):
                if (
                    archive.read(
                        "Otklik/runtime/packages/" + item.relative_to("src").as_posix()
                    )
                    != item.read_bytes()
                ):
                    raise ValueError(item)
        elif not archive.read("Otklik.app/Contents/MacOS/Otklik").startswith(
            bytes.fromhex("cffaedfe0c000001")
        ):
            raise ValueError("Expected arm64 Mach-O")
    checksums.append(f"{sha256(path.read_bytes()).hexdigest()}  {path.name}")
(dist / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="ascii")
