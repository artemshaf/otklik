#!/bin/bash
# Python 3.14 environment with project dependencies, pyinstaller and pywebview
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
export PYTHONPATH="$PWD/src:$PWD"
python scripts/desktop_assets.py
python -m PyInstaller --windowed --name Otklik -y --noupx --icon build/Otklik.icns \
 --osx-bundle-identifier local.otklik.desktop --paths src \
 --collect-submodules hh_applicant_tool.operations --copy-metadata hh-applicant-tool \
 --add-data 'NOTICE.txt:.' --add-data 'panel.html:.' --add-data 'panel.js:.' --add-data 'panel.css:.' \
 --add-data 'templates/profile.env:templates' --add-data 'build/seed/profiles:profiles' panel.py
codesign --verify --deep --strict dist/Otklik.app
rm -f dist/Otklik-macOS-arm64.zip
ditto -c -k --keepParent dist/Otklik.app dist/Otklik-macOS-arm64.zip
