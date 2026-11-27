#!/bin/sh
# Standby алғаш іске қосылғанда primary көшірмесін pg_basebackup арқылы алады.
set -e
if [ ! -s "$PGDATA/PG_VERSION" ]; then
  mkdir -p "$PGDATA"
  chown -R postgres:postgres "$PGDATA"
  until pg_isready -h postgres_primary -U appuser -d projectdb; do sleep 2; done
  export PGPASSWORD="$REPL_PASSWORD"
  gosu postgres pg_basebackup -h postgres_primary -D "$PGDATA" -U replicator -Fp -Xs -P -R
  echo "primary_conninfo = 'host=postgres_primary user=replicator password=$REPL_PASSWORD'" >> "$PGDATA/postgresql.auto.conf"
  chmod 700 "$PGDATA"
fi
exec docker-entrypoint.sh postgres -c hot_standby=on
