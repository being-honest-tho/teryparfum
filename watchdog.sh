#!/bin/bash
# Chien de garde TeryParfum — relance le serveur Flask s'il est tombé.
# CHIRURGICAL : ne tue que le PID enregistré dans server.pid (jamais de pkill global).
# PYTHON EXPLICITE : /usr/bin/python3 (Flask installé) — le python du venv Hermes n'a pas Flask.
APP_DIR=/mnt/c/Users/Robii/Videos/teryparfum
PIDFILE="$APP_DIR/server.pid"
LOG=/tmp/teryparfum.log
PY=/usr/bin/python3
LOCK=/tmp/teryparfum_watchdog.lock

is_up() { curl -sf --max-time 4 http://127.0.0.1:8790/ >/dev/null 2>&1; }

# verrou : un seul watchdog agit à la fois (cron + manuel peuvent se chevaucher)
exec 9>"$LOCK"
flock -n 9 || exit 0

if ! is_up; then
  if [ -f "$PIDFILE" ]; then
    kill "$(cat "$PIDFILE")" 2>/dev/null
    rm -f "$PIDFILE"
    sleep 1
  fi
  cd "$APP_DIR" || exit 1
  # 9>&- : le serveur n'hérite PAS du fd de verrou (sinon le verrou reste tenu à vie)
  nohup "$PY" app.py >> "$LOG" 2>&1 < /dev/null 9>&- &
  echo $! > "$PIDFILE"
  # attente de démarrage : jusqu'à 10 s (le serveur peut être lent sous charge)
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    is_up && break
    sleep 1
  done
  if is_up; then
    echo "[$(date '+%F %T')] TeryParfum relancé (pid $(cat "$PIDFILE")) — http://localhost:8790"
  else
    echo "[$(date '+%F %T')] TeryParfum : échec de relance — voir $LOG"
  fi
fi
