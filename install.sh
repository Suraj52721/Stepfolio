#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
dest="$HOME/.local/share/Stepfolio"
mkdir -p "$dest" "$HOME/.local/bin" "$HOME/.local/share/applications"
install -m 755 app.py "$dest/app.py"
install -m 644 index.html package.json package-lock.json "$dest/"
npm ci --prefix "$dest" --ignore-scripts
ln -sfn "$dest/app.py" "$HOME/.local/bin/stepfolio"
cat > "$HOME/.local/share/applications/stepfolio.desktop" <<ENTRY
[Desktop Entry]
Type=Application
Name=Stepfolio
Comment=Step-by-step mathematics notebook
Exec="$dest/app.py"
Icon=accessories-text-editor
Categories=Education;Science;Math;
Terminal=false
ENTRY
