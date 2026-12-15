#!/bin/sh
# Runs once, when the postgres container starts on an empty volume. The roles of migrate, web app and worker;
# their rights on the tables come from the migrations. A password changed later needs ALTER ROLE.
set -e

# app_owner is no superuser: it owns the database and so its schema, and may create the trusted extension
# fuzzystrmatch. :'name' quotes the value as a literal, so no password can break out of the statement
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v db="$POSTGRES_DB" \
    -v owner_password="$OWNER_DB_PASSWORD" \
    -v web_password="$WEB_DB_PASSWORD" \
    -v worker_password="$WORKER_DB_PASSWORD" <<'SQL'
CREATE ROLE app_owner LOGIN PASSWORD :'owner_password';
CREATE ROLE app_web LOGIN PASSWORD :'web_password';
CREATE ROLE app_worker LOGIN PASSWORD :'worker_password';
ALTER DATABASE :"db" OWNER TO app_owner;
REVOKE TEMPORARY ON DATABASE :"db" FROM PUBLIC;
SQL
