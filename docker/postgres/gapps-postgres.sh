#!/usr/bin/env bash
#
# Entrypoint of the gapps postgres image. Adds the logging and pgaudit settings
# to the server command line, starts a small helper for database setup and log
# retention, then hands over to the official docker-entrypoint.sh.
#
# All settings come from environment variables (set them in .env):
#
#   PGAUDIT_ENABLED           true    load pgaudit (false = plain Postgres logging only)
#   PGAUDIT_LOG               ddl,role,misc_set
#                                     statement classes logged for every role that has
#                                     no role specific setting (see gapps-db-setup.sh)
#   PG_LOG_DESTINATION        jsonlog jsonlog (one JSON object per line), csvlog or
#                                     stderr (= docker logs, no files)
#   PG_LOG_DIR                /var/log/postgresql   (mount a volume here)
#   PG_LOG_RETENTION_DAYS     365     delete log files older than this, 0 = keep all
#   PG_LOG_CONNECTIONS        on      log connections and disconnections
#
# Timestamps in the log are UTC, like the gapps JSON audit log.
set -euo pipefail

PGAUDIT_ENABLED="${PGAUDIT_ENABLED:-true}"
PGAUDIT_LOG="${PGAUDIT_LOG:-ddl,role,misc_set}"
PG_LOG_DESTINATION="${PG_LOG_DESTINATION:-jsonlog}"
PG_LOG_DIR="${PG_LOG_DIR:-/var/log/postgresql}"
PG_LOG_RETENTION_DAYS="${PG_LOG_RETENTION_DAYS:-365}"
PG_LOG_CONNECTIONS="${PG_LOG_CONNECTIONS:-on}"
export PGAUDIT_ENABLED PG_LOG_DIR

log() { echo "[gapps-postgres] $*" >&2; }

# --- 1. refuse a data directory from another major version, with a clear message
if [ -n "${PGDATA:-}" ] && [ -s "$PGDATA/PG_VERSION" ]; then
    data_major="$(cat "$PGDATA/PG_VERSION")"
    if [ "$data_major" != "$PG_MAJOR" ]; then
        log "ERROR: the data directory $PGDATA is from PostgreSQL $data_major but this image is $PG_MAJOR."
        log "Set PG_MAJOR=$data_major in .env and run 'docker compose build postgres',"
        log "or move to $PG_MAJOR with a dump/restore (tools/backup.sh, tools/restore.sh)."
        exit 1
    fi
fi

# --- 2. server settings ----------------------------------------------------------
if [ "${1:-}" = "postgres" ]; then
    args=(
        -c log_timezone=UTC
        -c "log_line_prefix=%m [%p] %q%u@%d %r app=%a "
        -c log_statement=none
        -c "log_connections=$PG_LOG_CONNECTIONS"
        -c "log_disconnections=$PG_LOG_CONNECTIONS"
    )

    case "$PG_LOG_DESTINATION" in
        stderr)
            args+=(-c log_destination=stderr -c logging_collector=off)
            ;;
        jsonlog|csvlog)
            if [ "$PG_LOG_DESTINATION" = jsonlog ] && [ "${PG_MAJOR%%.*}" -lt 15 ]; then
                log "jsonlog needs PostgreSQL 15 or later, using csvlog"
                PG_LOG_DESTINATION=csvlog
            fi
            mkdir -p "$PG_LOG_DIR"
            if [ "$(id -u)" = 0 ]; then
                chown postgres:postgres "$PG_LOG_DIR"
                chmod 750 "$PG_LOG_DIR"
            fi
            # one file per UTC day: postgresql-YYYY-MM-DD.json (or .csv)
            args+=(
                -c "log_destination=$PG_LOG_DESTINATION"
                -c logging_collector=on
                -c "log_directory=$PG_LOG_DIR"
                -c "log_filename=postgresql-%Y-%m-%d.log"
                -c log_rotation_age=1d
                -c log_rotation_size=0
                -c log_truncate_on_rotation=off
                -c log_file_mode=0640
            )
            ;;
        *)
            log "ERROR: PG_LOG_DESTINATION must be jsonlog, csvlog or stderr (got '$PG_LOG_DESTINATION')"
            exit 1
            ;;
    esac

    if [ "$PGAUDIT_ENABLED" = "true" ]; then
        args+=(
            -c shared_preload_libraries=pgaudit
            -c "pgaudit.log=$PGAUDIT_LOG"
            -c pgaudit.log_catalog=off
            -c pgaudit.log_relation=on
            -c pgaudit.log_parameter=off
            -c pgaudit.log_statement_once=off
        )
    fi

    shift
    set -- postgres "${args[@]}" "$@"
fi

# --- 3. helper: database setup once the server accepts TCP connections, then
#        daily log retention. TCP is used to wait because the temporary server
#        that runs the init scripts on a new database only listens on the socket.
helper() {
    for _ in $(seq 1 120); do
        pg_isready -q -h 127.0.0.1 -p "${PGPORT:-5432}" && break
        sleep 2
    done
    for attempt in 1 2 3 4 5; do
        if gapps-db-setup.sh; then break; fi
        log "database setup failed (attempt $attempt), retrying in 10 seconds"
        sleep 10
    done
    if [ "$PG_LOG_DESTINATION" != stderr ] && [ "$PG_LOG_RETENTION_DAYS" -gt 0 ] 2>/dev/null; then
        while :; do
            find "$PG_LOG_DIR" -maxdepth 1 -type f -name 'postgresql-*' \
                -mtime +"$PG_LOG_RETENTION_DAYS" -print -delete 2>/dev/null \
                | sed 's/^/[gapps-postgres] removed old log file /' >&2 || true
            sleep 86400
        done
    fi
}

if [ "${1:-}" = "postgres" ]; then
    if [ "$$" = 1 ]; then
        # Without an init process the helper would become a child of the postmaster.
        log "WARNING: no init process (set 'init: true' on the postgres service);"
        log "run 'docker exec <db-container> gapps-db-setup.sh' by hand and prune $PG_LOG_DIR yourself"
    else
        # detach so the helper is adopted by the init process, not by postgres
        ( helper </dev/null & )
    fi
fi

exec docker-entrypoint.sh "$@"
