#!/usr/bin/env bash
#
# Idempotent database setup for gapps, run by gapps-postgres.sh at every start
# and safe to run by hand (for example after tools/restore.sh):
#
#   docker exec postgres gapps-db-setup.sh
#
# 1. creates the pgaudit extension when pgaudit is loaded
# 2. when POSTGRES_APP_USER is set: creates that login role for the app (no
#    superuser), makes it owner of the database and of the gapps tables, and
#    gives the app role and the admin role (POSTGRES_USER) their own pgaudit
#    classes, so direct admin work is logged in full while the app (which has
#    its own JSON audit log) only logs schema and privilege changes
#
# Settings (environment of the postgres container):
#   POSTGRES_USER / POSTGRES_DB          admin (superuser) role and database
#   POSTGRES_APP_USER                    app role, empty = the app uses POSTGRES_USER
#   POSTGRES_APP_PASSWORD                its password (required with POSTGRES_APP_USER)
#   PGAUDIT_LOG_APP    ddl,role                                  classes for the app role
#   PGAUDIT_LOG_ADMIN  ddl,role,write,read,function,misc_set     classes for POSTGRES_USER
set -euo pipefail

ADMIN="${POSTGRES_USER:-postgres}"
DB="${POSTGRES_DB:-$ADMIN}"
APP="${POSTGRES_APP_USER:-}"
APP_PW="${POSTGRES_APP_PASSWORD:-}"
PGAUDIT_ENABLED="${PGAUDIT_ENABLED:-true}"
PGAUDIT_LOG_APP="${PGAUDIT_LOG_APP:-ddl,role}"
PGAUDIT_LOG_ADMIN="${PGAUDIT_LOG_ADMIN:-ddl,role,write,read,function,misc_set}"

log() { echo "[gapps-db-setup] $*" >&2; }

# local socket as the admin role (trusted inside the container)
psql_admin() {
    psql -v ON_ERROR_STOP=1 -X -q -U "$ADMIN" -d "$DB" "$@"
}

# --- 1. pgaudit extension ------------------------------------------------------
preload="$(psql_admin -tAc "SHOW shared_preload_libraries")"
audit_loaded=false
case ",${preload// /}," in *,pgaudit,*) audit_loaded=true ;; esac

if [ "$PGAUDIT_ENABLED" = "true" ] && [ "$audit_loaded" = true ]; then
    psql_admin -c "CREATE EXTENSION IF NOT EXISTS pgaudit"
    log "pgaudit active: $(psql_admin -tAc "SHOW pgaudit.log") (default for roles without their own setting)"
else
    log "pgaudit not loaded, only standard Postgres logging"
fi

# --- 2. separate app role ----------------------------------------------------------
if [ -z "$APP" ]; then
    # The app connects as the admin role: no role specific audit setting, so the
    # global PGAUDIT_LOG applies (and a former PGAUDIT_LOG_ADMIN with "read" does not
    # flood the log with every query the app makes).
    psql_admin -c "ALTER ROLE \"$ADMIN\" RESET pgaudit.log" 2>/dev/null || true
    log "POSTGRES_APP_USER not set: the app uses the admin role '$ADMIN'"
    exit 0
fi

if ! [[ "$APP" =~ ^[a-z_][a-z0-9_]{0,62}$ ]]; then
    log "ERROR: POSTGRES_APP_USER must be lower case letters, digits and _ (got '$APP')"
    exit 1
fi
if [ "$APP" = "$ADMIN" ]; then
    log "ERROR: POSTGRES_APP_USER must differ from POSTGRES_USER"
    exit 1
fi
if [ -z "$APP_PW" ]; then
    log "ERROR: POSTGRES_APP_PASSWORD is required when POSTGRES_APP_USER is set"
    exit 1
fi

# The password must never end up in the audit log: switch statement logging off
# for this one session. That SET is itself logged (class misc_set) by design.
quiet_session="SET pgaudit.log = 'none'; SET log_statement = 'none';"
[ "$audit_loaded" = true ] || quiet_session="SET log_statement = 'none';"

exists="$(psql_admin -tA -v app="$APP" <<'SQL'
SELECT count(*) FROM pg_roles WHERE rolname = :'app';
SQL
)"
if [ "$exists" = "0" ]; then
    # one transaction, so the app never logs in before it owns the database
    psql_admin -1 -v app="$APP" -v pw="$APP_PW" -v db="$DB" <<SQL
$quiet_session
CREATE ROLE :"app" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'pw';
ALTER DATABASE :"db" OWNER TO :"app";
SQL
    log "created role '$APP'"
elif ! PGPASSWORD="$APP_PW" psql -X -q -h 127.0.0.1 -p "${PGPORT:-5432}" -U "$APP" -d "$DB" \
        -tAc "SELECT 1" >/dev/null 2>&1; then
    psql_admin -v app="$APP" -v pw="$APP_PW" <<SQL
$quiet_session
ALTER ROLE :"app" WITH LOGIN NOSUPERUSER PASSWORD :'pw';
SQL
    log "updated the password of role '$APP'"
fi

# Ownership: the database and every gapps object in schema public that the admin
# role still owns (a new install, a switch from the admin role, or a restore of a
# dump made with --no-owner). Objects that belong to an extension are left alone.
psql_admin -v app="$APP" -v admin="$ADMIN" -v db="$DB" <<'SQL'
ALTER DATABASE :"db" OWNER TO :"app";
SET gapps.app = :'app';
SET gapps.admin = :'admin';
DO $$
DECLARE
    app   text := current_setting('gapps.app');
    admin text := current_setting('gapps.admin');
    r     record;
    n     int := 0;
BEGIN
    -- tables, views, materialized views, foreign tables (owned sequences follow)
    FOR r IN
        SELECT c.oid::regclass AS obj
        FROM pg_class c
        JOIN pg_namespace ns ON ns.oid = c.relnamespace
        WHERE ns.nspname = 'public'
          AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
          AND pg_get_userbyid(c.relowner) = admin
          AND NOT EXISTS (SELECT 1 FROM pg_depend d
                          WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype = 'e')
    LOOP
        EXECUTE format('ALTER TABLE %s OWNER TO %I', r.obj, app);
        n := n + 1;
    END LOOP;
    -- sequences that are not tied to a column
    FOR r IN
        SELECT c.oid::regclass AS obj
        FROM pg_class c
        JOIN pg_namespace ns ON ns.oid = c.relnamespace
        WHERE ns.nspname = 'public'
          AND c.relkind = 'S'
          AND pg_get_userbyid(c.relowner) = admin
          AND NOT EXISTS (SELECT 1 FROM pg_depend d
                          WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid
                            AND d.deptype IN ('a', 'i', 'e'))
    LOOP
        EXECUTE format('ALTER SEQUENCE %s OWNER TO %I', r.obj, app);
        n := n + 1;
    END LOOP;
    -- enum and domain types (SQLAlchemy Enum columns)
    FOR r IN
        SELECT t.oid::regtype AS obj
        FROM pg_type t
        JOIN pg_namespace ns ON ns.oid = t.typnamespace
        WHERE ns.nspname = 'public'
          AND t.typtype IN ('e', 'd')
          AND pg_get_userbyid(t.typowner) = admin
          AND NOT EXISTS (SELECT 1 FROM pg_depend d
                          WHERE d.classid = 'pg_type'::regclass AND d.objid = t.oid AND d.deptype = 'e')
    LOOP
        EXECUTE format('ALTER TYPE %s OWNER TO %I', r.obj, app);
        n := n + 1;
    END LOOP;
    -- functions and procedures
    FOR r IN
        SELECT p.oid::regprocedure AS obj
        FROM pg_proc p
        JOIN pg_namespace ns ON ns.oid = p.pronamespace
        WHERE ns.nspname = 'public'
          AND pg_get_userbyid(p.proowner) = admin
          AND NOT EXISTS (SELECT 1 FROM pg_depend d
                          WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e')
    LOOP
        EXECUTE format('ALTER ROUTINE %s OWNER TO %I', r.obj, app);
        n := n + 1;
    END LOOP;
    IF n > 0 THEN
        RAISE NOTICE 'gapps-db-setup: % object(s) handed over to role %', n, app;
    END IF;
END
$$;
SQL

# Role specific audit classes
if [ "$PGAUDIT_ENABLED" = "true" ] && [ "$audit_loaded" = true ]; then
    psql_admin -v app="$APP" -v admin="$ADMIN" -v lapp="$PGAUDIT_LOG_APP" -v ladmin="$PGAUDIT_LOG_ADMIN" <<'SQL'
ALTER ROLE :"app" SET pgaudit.log = :'lapp';
ALTER ROLE :"admin" SET pgaudit.log = :'ladmin';
SQL
    log "pgaudit classes: app role '$APP' = $PGAUDIT_LOG_APP, admin role '$ADMIN' = $PGAUDIT_LOG_ADMIN"
fi
log "the app connects as '$APP'"
