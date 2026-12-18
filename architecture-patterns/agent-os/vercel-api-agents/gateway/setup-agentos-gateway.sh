#!/usr/bin/env bash
# Ekamyth Agent OS gateway for a Vercel (or any) app that calls Claude.
# Run ON your own Linux server (Ubuntu 24.04), as a normal user with sudo:
#   bash setup-agentos-gateway.sh [your-domain]      set it up (or update it)
#   bash setup-agentos-gateway.sh --check            only look: say what it would do, change nothing
#   --install-id <id>   the Install id from your Agent OS invitation (asked once, to activate this server;
#                       its Secret code is typed at a hidden prompt, never on the command line)
# No domain? It uses <your-ip>.sslip.io so HTTPS still works.
# Already running Agent OS on this server? It finds it, leaves it as it is, and only adds the front door.
set -euo pipefail
BASE=https://install.ekamyth.ai
PATTERN_URL=${AGENTOS_PATTERN_URL:-https://raw.githubusercontent.com/ekamyth/ekamyth/main/architecture-patterns/agent-os/vercel-api-agents}
AOS=$HOME/agentos; GATE=$HOME/agentos-gate; NEW_PORT=8090
stop() { echo "STOPPED: $*"; echo "Nothing was changed."; exit 1; }
CHECK=0; NAME_ARG=""; INSTALL_ID=""
while [ $# -gt 0 ]; do
  case $1 in
    --check) CHECK=1 ;;
    --install-id) INSTALL_ID=${2:-}; shift ;;
    --install-id=*) INSTALL_ID=${1#*=} ;;
    -*) stop "unknown option $1" ;;
    *) NAME_ARG=$1 ;;
  esac
  shift
done

# ---- 1. Is Agent OS already here? -------------------------------------------------------------
HERO_BIN=""; MINE=0
if [ -x "$AOS/bin/hero" ]; then HERO_BIN=$AOS/bin/hero; MINE=1       # put here by this script before
elif command -v hero >/dev/null 2>&1; then HERO_BIN=$(command -v hero)  # installed some other way
fi
RUNNING=$(pgrep -af '[h]ero proxy' | grep -v -- '--service-status' || true)
N=$( [ -n "$RUNNING" ] && printf '%s\n' "$RUNNING" | wc -l | tr -d ' ' || echo 0)
PORT=""; MODE=""
if [ "$N" -ge 1 ] && [ -n "${AGENTOS_PORT:-}" ]; then
  RUNNING=$(printf '%s\n' "$RUNNING" | grep -- "--port $AGENTOS_PORT\( \|$\)" || true)
  N=$( [ -n "$RUNNING" ] && printf '%s\n' "$RUNNING" | wc -l | tr -d ' ' || echo 0)
  [ "$N" = 1 ] || stop "no single running Agent OS proxy uses --port $AGENTOS_PORT."
fi
if [ "$N" -gt 1 ]; then
  stop "$N Agent OS proxies are running here. Run again with AGENTOS_PORT=<the one to use>."
elif [ "$N" -eq 1 ]; then
  CMD=$RUNNING
  case " $CMD " in *" --expose "*) stop "your Agent OS proxy is already open to the network (--expose): calls could skip the door. Run it on loopback first.";; esac
  H=$(sed -n 's/.* --host \([^ ]*\).*/\1/p' <<<"$CMD"); [ -z "$H" ] || [ "$H" = 127.0.0.1 ] || [ "$H" = localhost ] \
    || stop "your Agent OS proxy listens on $H, not loopback: calls could skip the door."
  case " $CMD " in *" --upstream-auth caller "*) ;; *)
    stop "your Agent OS proxy uses a provider key kept on this server. Through the door, every caller would spend that key. Restart it with '--upstream-auth caller' (callers bring their own key), then run this again.";; esac
  PORT=$(sed -n 's/.* --port \([0-9]*\).*/\1/p' <<<"$CMD")
  [ -n "$PORT" ] || stop "found your Agent OS proxy but it was started without --port. Restart it with --port <n>, then run this again."
  MODE=use-running
elif [ -n "$HERO_BIN" ] && [ "$MINE" = 0 ]; then
  MODE=use-installed; PORT=${AGENTOS_PORT:-$NEW_PORT}
else
  MODE=install; PORT=${AGENTOS_PORT:-$NEW_PORT}
fi
if [ -n "$HERO_BIN" ] && ! "$HERO_BIN" proxy --help 2>/dev/null | grep -q -- '--upstream-auth caller'; then
  [ "$MODE" = install ] || stop "your Agent OS ($("$HERO_BIN" --version 2>/dev/null | head -1)) is too old for apps that bring their own key. Update it, then run this again."
fi

# Agent OS is by invitation: a service is installed only on an activated server (`hero setup redeem`).
ACTIVE=0
if [ "$MODE" = use-running ]; then ACTIVE=1
elif [ -n "$HERO_BIN" ] && "$HERO_BIN" setup access >/dev/null 2>&1; then ACTIVE=1
fi
[ "$ACTIVE" = 1 ] || [ -n "$INSTALL_ID" ] || stop "Agent OS is by invitation and is not active on this server yet. Run again with --install-id <the Install id from your invitation>; it asks for the invitation's Secret code at a hidden prompt."
echo "Found: $( [ -n "$HERO_BIN" ] && "$HERO_BIN" --version 2>/dev/null | head -1 || echo 'no Agent OS' )"
case $MODE in
  use-running)   echo "Plan: keep your running Agent OS on port $PORT as it is; add the front door in front of it." ;;
  use-installed) echo "Plan: keep your Agent OS install ($HERO_BIN); run it as a service on port $PORT; add the front door." ;;
  install)       echo "Plan: install the latest Agent OS, run it as a service on port $PORT; add the front door." ;;
esac
if [ -s /etc/caddy/Caddyfile ] && ! grep -q '^# agentos-gateway' /etc/caddy/Caddyfile \
   && grep -v '^\s*#' /etc/caddy/Caddyfile | grep -q '[^[:space:]]' \
   && ! grep -q '/usr/share/caddy' /etc/caddy/Caddyfile; then
  stop "Caddy here already serves your own sites (/etc/caddy/Caddyfile). Add the door to it by hand: reverse_proxy 127.0.0.1:8095"
fi
[ "$CHECK" = 1 ] && { echo "(--check: nothing was changed)"; exit 0; }

# ---- 2. Install ----------------------------------------------------------------------------------
echo "1/5 Installing system packages (python3-venv, curl, caddy)…"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-venv curl caddy jq >/dev/null

if [ "$MODE" = install ]; then
  echo "2/5 Installing the latest Agent OS build…"
  META=$(curl -fsSL $BASE/latest.json); WHEEL=$(jq -r .wheel <<<"$META"); SHA=$(jq -r .sha256 <<<"$META")
  TMP=$(mktemp -d); curl -fsSLo "$TMP/$WHEEL" "$BASE/$WHEEL"
  echo "$SHA  $TMP/$WHEEL" | sha256sum -c - >/dev/null || { echo "download check failed"; exit 1; }
  [ -d "$AOS" ] || python3 -m venv "$AOS"
  "$AOS/bin/pip" install -q --upgrade "$TMP/$WHEEL"; rm -rf "$TMP"
  HERO_BIN=$AOS/bin/hero
else
  echo "2/5 Keeping your Agent OS as installed."
fi
if [ "$ACTIVE" = 0 ]; then
  echo "   Activating Agent OS on this server with your invitation (type its Secret code; it is not shown)…"
  "$HERO_BIN" setup redeem --no-connect "$INSTALL_ID" </dev/tty || { echo "STOPPED: activation was refused (reason above). Agent OS is installed but not started."; exit 1; }
fi
U=$(id -un)
if [ "$MODE" != use-running ]; then
  # Agent OS supervises itself (systemd --user). Linger keeps it running after logout and across reboots.
  sudo loginctl enable-linger "$U"
  "$HERO_BIN" proxy --install-service --port "$PORT" --upstream-auth caller
fi

echo "3/5 Creating your front-door secret…"
mkdir -p "$GATE/callers"; chmod 700 "$GATE" "$GATE/callers"
[ -s "$GATE/secret" ] || (umask 077; head -c 24 /dev/urandom | base64 | tr -d '/+=' > "$GATE/secret")
HERE=""; [ -f "${BASH_SOURCE[0]:-}" ] && HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)   # empty under curl | bash
if [ -n "$HERE" ] && [ -f "$HERE/gate.py" ]; then cp "$HERE/gate.py" "$GATE/gate.py"   # run from a clone
else curl -fsSLo "$GATE/gate.py" "$PATTERN_URL/gateway/gate.py"                       # run via curl | bash
fi

echo "4/5 Starting the front door (survives reboots)…"
sudo tee /etc/systemd/system/agentos-gate.service >/dev/null <<EOF
[Unit]
Description=Ekamyth Agent OS front door (per-app secret check, model-call paths only)
After=network-online.target
[Service]
User=$U
WorkingDirectory=$GATE
Environment=GATE_UPSTREAM_PORT=$PORT
ExecStart=/bin/sh -c 'GATE_SECRET="\$(cat $GATE/secret)" exec python3 gate.py'
Restart=always
[Install]
WantedBy=multi-user.target
EOF
NAME="${NAME_ARG:-$(curl -fsS https://checkip.amazonaws.com | tr . -).sslip.io}"
printf '# agentos-gateway (written by setup-agentos-gateway.sh)\n%s {\n\treverse_proxy 127.0.0.1:8095\n}\n' "$NAME" \
  | sudo tee /etc/caddy/Caddyfile >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now agentos-gate >/dev/null 2>&1; sudo systemctl restart agentos-gate
sudo systemctl enable caddy >/dev/null 2>&1; sudo systemctl restart caddy

echo "5/5 Checking…"
code=$(curl -s -o /dev/null -w '%{http_code}' -m 5 "http://127.0.0.1:$PORT/healthz" || true)
[ "$code" = 200 ] && echo "   Agent OS answers on 127.0.0.1:$PORT (good)" || echo "   Agent OS did not answer on 127.0.0.1:$PORT ($code)"
echo "   waiting for the HTTPS certificate (usually under 2 minutes)…"
for _ in $(seq 1 24); do   # the first certificate can need a retry or two
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 10 -X POST "https://$NAME/v1/messages" || true)
  [ "$code" = 000 ] || break; sleep 10
done
[ "$code" = 403 ] && echo "   front door is up and refuses calls without the secret (good)" \
                  || echo "   front door answered $code (expected 403). Are ports 80 and 443 open on this server? (sudo journalctl -u caddy)"

cat <<EOF

Done. In your Vercel project set these two environment variables, then redeploy:
  ANTHROPIC_BASE_URL = https://$NAME
  GATE_SECRET        = (run: cat $GATE/secret)
and add one line where you create the Anthropic client:
  defaultHeaders: { "x-gate-secret": process.env.GATE_SECRET }
Another app? Give it its own secret (the log then names it; delete the file to cut it off):
  (umask 077; head -c 24 /dev/urandom | base64 | tr -d '/+=' > $GATE/callers/<app-name>)

Your rules live on this server. To see them (only a person at this terminal can change them):
  $HERO_BIN govern list
Undo the door: sudo systemctl disable --now agentos-gate caddy
EOF
if [ "$MODE" != use-running ]; then echo "Undo the Agent OS service: $HERO_BIN proxy --uninstall-service"; fi
