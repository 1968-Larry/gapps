# Postgres for gapps with pgaudit and file based audit/connection logging.
#
# PG_MAJOR must match the major version of an existing data directory
# (cat $PGDATA/PG_VERSION). Changing it on an existing database needs a
# dump/restore (tools/backup.sh + tools/restore.sh), not just a rebuild.
# Set PG_MAJOR in .env. The ARG keeps Dependabot from proposing major upgrades;
# minor updates come with "docker compose build --pull postgres".
ARG PG_MAJOR=18
FROM postgres:${PG_MAJOR}
ARG PG_MAJOR

# The official Debian based image already has the apt.postgresql.org (PGDG)
# repository configured, which ships pgaudit for every supported major version.
RUN apt-get update \
 && apt-get install -y --no-install-recommends "postgresql-${PG_MAJOR}-pgaudit" \
 && rm -rf /var/lib/apt/lists/*

COPY gapps-postgres.sh gapps-db-setup.sh /usr/local/bin/
RUN chmod 755 /usr/local/bin/gapps-postgres.sh /usr/local/bin/gapps-db-setup.sh \
 && mkdir -p /var/log/postgresql \
 && chown postgres:postgres /var/log/postgresql \
 && chmod 750 /var/log/postgresql

ENTRYPOINT ["gapps-postgres.sh"]
CMD ["postgres"]
