-- Runs once on first container creation (postgres image convention:
-- anything in /docker-entrypoint-initdb.d/). Gives the OCL/integration test
-- suite (Section 10) its own database, separate from the dev DB, since
-- tests/ocl/conftest.py does Base.metadata.drop_all() at session teardown.
CREATE DATABASE feedforge_test;
