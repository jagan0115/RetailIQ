-- Runs once, via the official PostgreSQL container, on a NEW data volume.
-- Keep the cluster administrator local to the DB container's Unix socket.
\getenv app_password POSTGRES_PASSWORD
BEGIN;
CREATE ROLE retailiq LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB PASSWORD :'app_password';
ALTER DATABASE retailiq OWNER TO retailiq;
ALTER ROLE postgres PASSWORD NULL;
COMMIT;
