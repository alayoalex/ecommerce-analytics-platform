#!/usr/bin/env bash
# =============================================================================
# reset_pipeline.sh — wipe the CDC pipeline state and start it again from zero.
#
# Cleans, in this order:
#   1. Airflow       pauses dag_cdc_sync / dag_medallion_transform (no re-registration races)
#   2. Kafka Connect deletes both connectors
#   3. Kafka         stops Connect, deletes the ecommerce.public.* topics, the sink consumer
#                    group and debezium_offsets (otherwise Debezium resumes and skips the
#                    initial snapshot), then starts Connect again
#   4. Postgres      drops the Debezium replication slot, empties the transactional tables
#                    (seed.py reset) — the product catalog is kept
#   5. MinIO         empties raw/topics
#   6. Kafka Connect re-registers both connectors (Debezium snapshots the tables again)
#   7. (optional)    re-streams simulated orders and waits for the sink to catch up
#
# Bronze/Silver/Gold are NOT touched: the Spark jobs rebuild them with createOrReplace.
#
# Usage (from the project root, Git Bash / WSL / Linux):
#   bash scripts/reset_pipeline.sh --dry-run                # show what it would do
#   bash scripts/reset_pipeline.sh                          # ask for confirmation, then reset
#   bash scripts/reset_pipeline.sh --yes --stream           # no prompt, re-stream 2000 orders
#   bash scripts/reset_pipeline.sh --yes --stream --trigger # ...and run the medallion DAG after
# =============================================================================
set -euo pipefail

# Git Bash on Windows rewrites arguments that start with "/" (e.g. container paths).
export MSYS_NO_PATHCONV=1

PROJECT="${PROJECT:-01-ecommerce-analytics-platform}"
CONNECT_URL="${CONNECT_URL:-http://localhost:8083}"
SLOT_NAME="${SLOT_NAME:-debezium_slot}"
SINK_GROUP="${SINK_GROUP:-connect-s3-sink-connector}"
TOPIC_REGEX='ecommerce\.public\..*'
CDC_CONNECTOR="ecommerce-postgres-connector"
SINK_CONNECTOR="s3-sink-connector"
PAUSE_DAGS=(dag_cdc_sync dag_medallion_transform)
SINK_ROTATE_WAIT="${SINK_ROTATE_WAIT:-75}"   # rotate.schedule.interval.ms is 60 s

ORDERS=2000
BACKFILL_DAYS=120
ASSUME_YES=0
DRY_RUN=0
STREAM=0
TRIGGER=0
KEEP_DAGS_PAUSED=0

usage() { sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --yes|-y)            ASSUME_YES=1 ;;
    --dry-run)           DRY_RUN=1 ;;
    --stream)            STREAM=1 ;;
    --trigger)           TRIGGER=1; STREAM=1 ;;
    --orders)            ORDERS="$2"; shift ;;
    --backfill-days)     BACKFILL_DAYS="$2"; shift ;;
    --keep-dags-paused)  KEEP_DAGS_PAUSED=1 ;;
    -h|--help)           usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
  shift
done

cd "$(dirname "$0")/.."   # project root, so infra/debezium/*.json resolves

KAFKA="${PROJECT}-kafka-1"
DEBEZIUM="${PROJECT}-debezium-1"
POSTGRES="${PROJECT}-postgres-1"
MINIO="${PROJECT}-minio-1"
BACKEND="${PROJECT}-backend-1"
SCHEDULER="${PROJECT}-airflow-scheduler-1"

step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
info() { printf '    %s\n' "$*"; }
die()  { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# Run a command, or only print it in --dry-run mode.
run() {
  if [[ $DRY_RUN -eq 1 ]]; then printf '    [dry-run] %s\n' "$*"; return 0; fi
  "$@"
}

# Like run, but a failure is reported and ignored (e.g. "connector already gone").
try() {
  if [[ $DRY_RUN -eq 1 ]]; then printf '    [dry-run] %s\n' "$*"; return 0; fi
  "$@" || info "(ignored, exit $?): $*"
}

# --- preflight ---------------------------------------------------------------
step "Preflight"
command -v docker >/dev/null || die "docker not found"
command -v curl   >/dev/null || die "curl not found"
for c in "$KAFKA" "$DEBEZIUM" "$POSTGRES" "$MINIO" "$BACKEND" "$SCHEDULER"; do
  if [[ $DRY_RUN -eq 1 ]]; then info "[dry-run] would require container: $c"; continue; fi
  [[ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null || true)" == "true" ]] \
    || die "container '$c' is not running (set PROJECT=... if your compose project has another name)"
  info "ok: $c"
done
[[ -f infra/debezium/register-connector.json && -f infra/debezium/register-s3-sink.json ]] \
  || die "infra/debezium/register-*.json not found (run from the project root)"

# --- confirmation ------------------------------------------------------------
cat <<EOF

This will DESTROY the following (the product catalog is kept):
  - Kafka topics matching ${TOPIC_REGEX}, the group ${SINK_GROUP}, and the topic debezium_offsets
  - Postgres rows in users, orders, order_items, user_events, inventory_movements, cart_items,
    user_profiles  (including users registered through the app)
  - MinIO objects under raw/topics/
  - the Debezium replication slot '${SLOT_NAME}'
Bronze/Silver/Gold tables stay until the next pipeline run replaces them.
EOF
if [[ $ASSUME_YES -ne 1 && $DRY_RUN -ne 1 ]]; then
  read -r -p "Type 'reset' to continue: " answer
  [[ "$answer" == "reset" ]] || { echo "Aborted."; exit 1; }
fi

# --- 1. Airflow --------------------------------------------------------------
step "1/7 Pausing Airflow DAGs that could re-register connectors or re-run Spark"
for dag in "${PAUSE_DAGS[@]}"; do
  try docker exec "$SCHEDULER" airflow dags pause "$dag"
done

# --- 2. Connectors -----------------------------------------------------------
step "2/7 Deleting connectors"
for name in "$SINK_CONNECTOR" "$CDC_CONNECTOR"; do
  if [[ $DRY_RUN -eq 1 ]]; then info "[dry-run] DELETE ${CONNECT_URL}/connectors/${name}"; continue; fi
  code=$(curl -s -o /dev/null -w '%{http_code}' -X DELETE "${CONNECT_URL}/connectors/${name}" || true)
  info "${name}: HTTP ${code} (204 = deleted, 404 = was not registered)"
done

# --- 3. Kafka ----------------------------------------------------------------
step "3/7 Stopping Kafka Connect so its offsets topic can be recreated"
run docker stop "$DEBEZIUM"

step "3/7 Deleting Kafka topics, sink consumer group and Debezium offsets"
try docker exec "$KAFKA" kafka-topics --bootstrap-server localhost:9092 --delete --topic "$TOPIC_REGEX"
try docker exec "$KAFKA" kafka-topics --bootstrap-server localhost:9092 --delete --topic debezium_offsets
try docker exec "$KAFKA" kafka-consumer-groups --bootstrap-server localhost:9092 --delete --group "$SINK_GROUP"
if [[ $DRY_RUN -ne 1 ]]; then
  info "waiting for the broker to finish deleting..."
  for _ in $(seq 1 30); do
    left=$(docker exec "$KAFKA" kafka-topics --bootstrap-server localhost:9092 --list 2>/dev/null \
           | grep -cE '^(ecommerce\.public\..*|debezium_offsets)$' || true)
    [[ "$left" -eq 0 ]] && break
    sleep 2
  done
  [[ "$left" -eq 0 ]] || die "topics still present after 60 s: check 'kafka-topics --list'"
  info "topics gone"
fi

# --- 4. Postgres -------------------------------------------------------------
step "4/7 Dropping the replication slot '${SLOT_NAME}'"
# Kafka Connect is stopped, so the slot is no longer active and can be dropped.
try docker exec "$POSTGRES" psql -p 5433 -U ecommerce -d ecommerce -v ON_ERROR_STOP=1 -c \
  "SELECT pg_drop_replication_slot(slot_name) FROM pg_replication_slots WHERE slot_name = '${SLOT_NAME}';"

step "4/7 Emptying the transactional tables (seed.py reset; catalog kept)"
run docker exec "$BACKEND" python db/seed.py reset --yes

# --- 5. MinIO ----------------------------------------------------------------
step "5/7 Emptying MinIO raw/topics"
try docker exec "$MINIO" mc alias set local http://localhost:9000 minioadmin minioadmin
try docker exec "$MINIO" mc rm --recursive --force local/raw/topics

# --- 6. Restart Connect and re-register ---------------------------------------
step "6/7 Starting Kafka Connect and registering connectors"
run docker start "$DEBEZIUM"
if [[ $DRY_RUN -ne 1 ]]; then
  info "waiting for the Connect REST API..."
  for _ in $(seq 1 60); do
    curl -fsS "${CONNECT_URL}/connectors" >/dev/null 2>&1 && break
    sleep 3
  done
  curl -fsS "${CONNECT_URL}/connectors" >/dev/null || die "Kafka Connect did not come back on ${CONNECT_URL}"
fi
for f in register-connector.json register-s3-sink.json; do
  if [[ $DRY_RUN -eq 1 ]]; then info "[dry-run] POST ${CONNECT_URL}/connectors  <  infra/debezium/${f}"; continue; fi
  curl -fsS -X POST -H 'Content-Type: application/json' \
       --data @"infra/debezium/${f}" "${CONNECT_URL}/connectors" >/dev/null \
    || die "registering infra/debezium/${f} failed"
  info "registered ${f}"
done

# --- 7. Re-stream + wait ------------------------------------------------------
if [[ $STREAM -eq 1 ]]; then
  step "7/7 Streaming ${ORDERS} orders (backfill ${BACKFILL_DAYS} days)"
  run docker exec "$BACKEND" python db/seed.py stream \
      --orders-per-tick 10 --interval 1 --max-orders "$ORDERS" --backfill-days "$BACKFILL_DAYS"

  step "7/7 Waiting for the S3 sink to catch up"
  if [[ $DRY_RUN -eq 1 ]]; then
    info "[dry-run] poll consumer-group lag of ${SINK_GROUP} until 0, then sleep ${SINK_ROTATE_WAIT}s"
  else
    zero_streak=0
    for _ in $(seq 1 120); do
      lag=$(docker exec "$KAFKA" kafka-consumer-groups --bootstrap-server localhost:9092 \
              --describe --group "$SINK_GROUP" 2>/dev/null \
            | awk 'NR>1 && $6 ~ /^[0-9]+$/ {s+=$6} END{print s+0}')
      info "sink lag: ${lag}"
      if [[ "$lag" -eq 0 ]]; then zero_streak=$((zero_streak+1)); else zero_streak=0; fi
      [[ $zero_streak -ge 2 ]] && break
      sleep 10
    done
    # Lag 0 only means the records were *read*; small tables are committed to MinIO on the
    # next scheduled rotation, so give it time before Spark looks at raw/.
    info "sleeping ${SINK_ROTATE_WAIT}s for the sink's scheduled file rotation"
    sleep "$SINK_ROTATE_WAIT"
  fi
else
  step "7/7 Skipping re-stream (use --stream, or run seed.py stream yourself)"
fi

# --- Airflow: resume ------------------------------------------------------------
if [[ $KEEP_DAGS_PAUSED -eq 1 ]]; then
  step "DAGs left paused (--keep-dags-paused). Unpause them in the Airflow UI when ready."
else
  step "Unpausing Airflow DAGs"
  for dag in "${PAUSE_DAGS[@]}"; do try docker exec "$SCHEDULER" airflow dags unpause "$dag"; done
fi

if [[ $TRIGGER -eq 1 ]]; then
  step "Triggering dag_medallion_transform (Gold and the quality checks follow by dataset)"
  try docker exec "$SCHEDULER" airflow dags trigger dag_medallion_transform
fi

printf '\n\033[1;32mDone.\033[0m'
[[ $DRY_RUN -eq 1 ]] && printf ' (dry run: nothing was changed)'
printf '\n'
[[ $STREAM -eq 0 ]] && echo "Next: docker exec ${BACKEND} python db/seed.py stream --backfill-days ${BACKFILL_DAYS} ..., wait ~2 min, then trigger dag_medallion_transform."
exit 0
