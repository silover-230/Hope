#!/bin/bash
# Installation de Hope sur ton Mac :
#   curl -fsSL https://raw.githubusercontent.com/silover-230/Hope/main/installer.sh | bash
set -e
DEPOT="silover-230/Hope"
DOSSIER="$HOME/Hope"
echo ""
echo "🌈 Installation de Hope dans $DOSSIER"
echo ""

if ! command -v python3 >/dev/null 2>&1 || ! python3 -c "import sys; sys.exit(sys.version_info < (3, 9))" 2>/dev/null; then
  echo "❌ Il faut Python 3.9 ou plus. Tape  xcode-select --install  , attends la fin, puis relance."
  exit 1
fi

echo "⏳ 1/4 Téléchargement de Hope…"
TMP="$(mktemp -d)"
curl -fsSL "https://github.com/$DEPOT/archive/refs/heads/main.zip" -o "$TMP/hope.zip"
unzip -q "$TMP/hope.zip" -d "$TMP"
mkdir -p "$DOSSIER"
cp -R "$TMP"/*-main/. "$DOSSIER"/
rm -rf "$TMP"
cd "$DOSSIER"

echo "⏳ 2/4 Installation des outils (1 à 3 minutes)…"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt pynacl
.venv/bin/python -m playwright install chromium

echo "⏳ 3/4 Connexion à École Directe et réglages…"
.venv/bin/python -m hope.mac installer < /dev/tty

echo "⏳ 4/4 Lancement automatique toutes les heures…"
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Application Support/Hope"
PLIST="$HOME/Library/LaunchAgents/fr.hope.synchro.plist"
cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>fr.hope.synchro</string>
  <key>ProgramArguments</key>
  <array>
    <string>$DOSSIER/.venv/bin/python</string><string>-m</string><string>hope.mac</string><string>synchro</string>
  </array>
  <key>WorkingDirectory</key><string>$DOSSIER</string>
  <key>StartInterval</key><integer>3600</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Application Support/Hope/launchd.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Application Support/Hope/launchd.log</string>
</dict>
</plist>
PLIST
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"

echo ""
echo "✅ Hope est installé et se lancera tout seul toutes les heures (7h-22h), Mac allumé."
echo "   Pour voir où il en est :  cd ~/Hope && .venv/bin/python -m hope.mac etat"
echo ""
