-- Run once as the admin of the explicitly approved empty disposable Supabase project.
-- Use psql -X -v ON_ERROR_STOP=1 -1. This file contains no passwords.
CREATE ROLE deepfabric_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE deepfabric_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE SCHEMA deepfabric AUTHORIZATION deepfabric_migrator;
REVOKE ALL ON SCHEMA deepfabric FROM PUBLIC;
GRANT CONNECT ON DATABASE :"DBNAME" TO deepfabric_migrator, deepfabric_runtime;
GRANT USAGE ON SCHEMA deepfabric TO deepfabric_runtime;
ALTER ROLE deepfabric_migrator IN DATABASE :"DBNAME" SET search_path TO deepfabric;
ALTER ROLE deepfabric_runtime IN DATABASE :"DBNAME" SET search_path TO deepfabric;
ALTER ROLE deepfabric_migrator IN DATABASE :"DBNAME" SET timezone TO 'UTC';
ALTER ROLE deepfabric_runtime IN DATABASE :"DBNAME" SET timezone TO 'UTC';
