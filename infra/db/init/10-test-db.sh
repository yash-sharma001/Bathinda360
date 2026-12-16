#!/bin/sh
# Creates a separate database for automated tests, with PostGIS enabled in both.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-SQL
  CREATE EXTENSION IF NOT EXISTS postgis;
  CREATE EXTENSION IF NOT EXISTS pg_trgm;
  CREATE DATABASE bathinda360_test;
SQL
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname bathinda360_test <<-SQL
  CREATE EXTENSION IF NOT EXISTS postgis;
  CREATE EXTENSION IF NOT EXISTS pg_trgm;
SQL
