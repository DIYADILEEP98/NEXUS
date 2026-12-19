-- ============================================================
-- NEXUS - Database Bootstrap
-- ============================================================
--
-- Purpose:
--   Initialize the application database infrastructure.
--
-- Responsibilities:
--   1. Validate the target database.
--   2. Create the application role when missing.
--   3. Verify restricted application privileges.
--   4. Create the application schema.
--   5. Configure schema permissions.
--   6. Configure the application search path.
--
-- Passwords are managed separately by the bootstrap script.
-- Existing application passwords are preserved.
--
-- ============================================================

BEGIN;


-- ============================================================
-- 1. Validate the target database
-- ============================================================

DO $$
BEGIN

    IF current_database() <> 'nexus_db' THEN

        RAISE EXCEPTION
            'Bootstrap must run against nexus_db';

    END IF;

    IF current_user <> 'nexus_admin' THEN

        RAISE EXCEPTION
            'Bootstrap must run as nexus_admin';

    END IF;

END
$$;


-- ============================================================
-- 2. Create the application role
-- ============================================================

DO $$
BEGIN

    IF NOT EXISTS (
        SELECT 1
        FROM pg_roles
        WHERE rolname = 'nexus_user'
    ) THEN

        CREATE ROLE nexus_user
        WITH
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION
            NOBYPASSRLS;

        RAISE NOTICE 'Application role created';

    ELSE

        RAISE NOTICE 'Application role already exists';

    END IF;

END
$$;


-- ============================================================
-- 3. Validate application role attributes
-- ============================================================

DO $$
BEGIN

    IF EXISTS (
        SELECT 1
        FROM pg_roles
        WHERE rolname = 'nexus_user'
        AND (
            rolsuper
            OR rolcreatedb
            OR rolcreaterole
            OR rolreplication
            OR rolbypassrls
            OR NOT rolcanlogin
        )
    ) THEN

        RAISE EXCEPTION
            'Application role has unexpected privileges';

    END IF;

    RAISE NOTICE 'Application role attributes verified';

END
$$;


-- ============================================================
-- 4. Configure database connectivity
-- ============================================================

GRANT CONNECT
ON DATABASE nexus_db
TO nexus_user;


-- ============================================================
-- 5. Create the application schema
-- ============================================================

CREATE SCHEMA IF NOT EXISTS nexus
AUTHORIZATION nexus_admin;


-- ============================================================
-- 6. Validate schema ownership
-- ============================================================

DO $$
BEGIN

    IF NOT EXISTS (
        SELECT 1
        FROM pg_namespace
        WHERE nspname = 'nexus'
        AND pg_get_userbyid(nspowner) = 'nexus_admin'
    ) THEN

        RAISE EXCEPTION
            'Unexpected owner for nexus schema';

    END IF;

END
$$;


-- ============================================================
-- 7. Configure schema permissions
-- ============================================================

REVOKE CREATE
ON SCHEMA nexus
FROM PUBLIC;

REVOKE CREATE
ON SCHEMA public
FROM PUBLIC;

REVOKE CREATE
ON SCHEMA nexus
FROM nexus_user;

REVOKE CREATE
ON SCHEMA public
FROM nexus_user;

GRANT USAGE
ON SCHEMA nexus
TO nexus_user;


-- ============================================================
-- 8. Configure application search path
-- ============================================================

ALTER ROLE nexus_user
IN DATABASE nexus_db
SET search_path TO nexus;


-- ============================================================
-- 9. Validate effective schema permissions
-- ============================================================

DO $$
BEGIN

    IF NOT has_database_privilege(
        'nexus_user',
        'nexus_db',
        'CONNECT'
    ) THEN

        RAISE EXCEPTION
            'Application role cannot connect to database';

    END IF;

    IF NOT has_schema_privilege(
        'nexus_user',
        'nexus',
        'USAGE'
    ) THEN

        RAISE EXCEPTION
            'Application role cannot access nexus schema';

    END IF;

    IF has_schema_privilege(
        'nexus_user',
        'nexus',
        'CREATE'
    ) THEN

        RAISE EXCEPTION
            'Application role can create nexus tables';

    END IF;

    IF has_schema_privilege(
        'nexus_user',
        'public',
        'CREATE'
    ) THEN

        RAISE EXCEPTION
            'Application role can create public tables';

    END IF;

    RAISE NOTICE 'Schema permissions verified';

END
$$;


-- ============================================================
-- 10. Commit infrastructure changes
-- ============================================================

COMMIT;