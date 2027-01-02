-- INACTIVE review package after scope-capture.sql, NOT a migration/installer.
-- One owner-staged authorization per installation, disabled by default. No
-- login, approval, live credential, service, journal or provider call is created.
-- Only the separately authenticated TRUSTED CUSTODY program may execute public
-- commands. SQL cannot authenticate a provider response or run shared Python
-- clinical validation. Never grant these commands to an API/controller login.
CREATE ROLE {owner} NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA {calls} AUTHORIZATION {owner};
REVOKE ALL ON SCHEMA {calls} FROM PUBLIC;

CREATE TABLE {calls}.installation (
    slot integer PRIMARY KEY CHECK (slot = 1),
    database_oid oid NOT NULL,
    database_name name NOT NULL,
    database_id uuid NOT NULL,
    epoch_id uuid NOT NULL,
    enabled boolean NOT NULL DEFAULT false,
    quarantined boolean NOT NULL DEFAULT false,
    CHECK (NOT (enabled AND quarantined))
);

-- A committed recovery latch is terminal for this installation. No prepared
-- command clears it. An administrator/restore can still bypass local SQL, so
-- independently retained history and admission before ingress remain mandatory.
CREATE FUNCTION {calls}._installation_forward_only() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $installation_guard$
BEGIN
    IF TG_OP <> 'UPDATE'
       OR (OLD.quarantined AND (NOT NEW.quarantined OR NEW.enabled
          OR to_jsonb(NEW) IS DISTINCT FROM to_jsonb(OLD))) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    RETURN NEW;
END;
$installation_guard$;
ALTER FUNCTION {calls}._installation_forward_only() OWNER TO {owner};
REVOKE ALL ON FUNCTION {calls}._installation_forward_only() FROM PUBLIC;
CREATE TRIGGER installation_forward_only BEFORE UPDATE OR DELETE ON {calls}.installation
    FOR EACH ROW EXECUTE FUNCTION {calls}._installation_forward_only();
CREATE TABLE {calls}.authorization (
    slot integer PRIMARY KEY REFERENCES {calls}.installation(slot) CHECK (slot = 1),
    operation_id uuid NOT NULL UNIQUE,
    custody_oid oid NOT NULL,
    custody_name name NOT NULL,
    clinical_oid oid NOT NULL,
    clinical_name name NOT NULL,
    tenant_id uuid NOT NULL,
    actor_id uuid NOT NULL,
    request_id text NOT NULL CHECK (length(request_id) BETWEEN 1 AND 120),
    -- Exact UTC-canonical ReviewedCallPin, checked and hashed by trusted Python
    -- inside the locked transaction. A matching hash alone is NOT owner consent.
    pin text NOT NULL CHECK (octet_length(pin) BETWEEN 1 AND 4096),
    pin_sha256 text NOT NULL CHECK (pin_sha256 ~ '^[a-f0-9]{{64}}$'),
    snapshot jsonb NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
    config jsonb NOT NULL CHECK (jsonb_typeof(config) = 'object'),
    enabled boolean NOT NULL DEFAULT false,
    phase text NOT NULL DEFAULT 'staged' CHECK (phase IN ('staged','checkpointed','published')),
    checkpoint_at timestamptz,
    deadline timestamptz,
    published_at timestamptz,
    FOREIGN KEY (tenant_id, actor_id)
        REFERENCES {product}.tenant_membership(tenant_id, user_id),
    CHECK ((phase = 'staged' AND checkpoint_at IS NULL AND deadline IS NULL AND published_at IS NULL)
        OR (phase = 'checkpointed' AND checkpoint_at IS NOT NULL AND deadline IS NOT NULL
            AND deadline > checkpoint_at
            AND published_at IS NULL)
        OR (phase = 'published' AND checkpoint_at IS NOT NULL AND deadline IS NOT NULL
            AND published_at IS NOT NULL AND deadline > checkpoint_at
            AND published_at >= checkpoint_at AND published_at < deadline))
);
CREATE TABLE {calls}.comparison (
    operation_id uuid PRIMARY KEY REFERENCES {calls}.authorization(operation_id),
    candidate jsonb NOT NULL CHECK (jsonb_typeof(candidate) = 'object'
        AND octet_length(candidate::text) <= 256000),
    observation jsonb NOT NULL CHECK (jsonb_typeof(observation) = 'object'
        AND octet_length(observation::text) <= 4096),
    created_at timestamptz NOT NULL
);
ALTER TABLE {calls}.installation OWNER TO {owner};
ALTER TABLE {calls}.authorization OWNER TO {owner};
ALTER TABLE {calls}.comparison OWNER TO {owner};
REVOKE ALL ON ALL TABLES IN SCHEMA {calls} FROM PUBLIC;

-- Separate manually admitted operator login. Never grant this command/table to
-- custody, clinical, API, generic jobs or any role runner. Disabled by default.
CREATE TABLE {calls}.recovery_principal (
    slot integer PRIMARY KEY REFERENCES {calls}.installation(slot) CHECK (slot = 1),
    login_oid oid NOT NULL UNIQUE,
    login_name name NOT NULL UNIQUE,
    enabled boolean NOT NULL DEFAULT false
);
ALTER TABLE {calls}.recovery_principal OWNER TO {owner};
REVOKE ALL ON TABLE {calls}.recovery_principal FROM PUBLIC;

CREATE FUNCTION {calls}.quarantine(p_pin text) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path = pg_catalog, pg_temp SET row_security = on SET lock_timeout = '2s'
AS $quarantine$
DECLARE installation record; call_value record;
BEGIN
    -- Same outer lock order as dispatch/publication. A transaction already
    -- admitted may finish first; quarantine ACK never retracts earlier I/O.
    SELECT i.* INTO installation FROM {calls}.installation i
      JOIN pg_catalog.pg_database d ON d.oid=i.database_oid AND d.datname=i.database_name
      WHERE i.slot=1 AND d.datname=current_database() FOR UPDATE OF i;
    IF NOT FOUND OR octet_length(p_pin) NOT BETWEEN 1 AND 4096 THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    PERFORM 1 FROM {calls}.recovery_principal p
      JOIN pg_catalog.pg_roles r ON r.oid=p.login_oid AND r.rolname=p.login_name
      WHERE p.slot=1 AND p.enabled AND r.rolname=session_user AND r.rolcanlogin
        AND NOT r.rolinherit
        AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
        AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m
                        WHERE m.member=r.oid OR m.roleid=r.oid)
        AND NOT EXISTS (SELECT 1 FROM {calls}.reader v WHERE v.login_oid=r.oid)
      FOR SHARE OF p;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    SELECT a.* INTO call_value FROM {calls}.authorization a
      WHERE a.slot=1 AND a.pin=p_pin AND a.custody_oid <> a.clinical_oid
        AND a.custody_oid <> (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=session_user)
        AND a.clinical_oid <> (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=session_user)
      FOR UPDATE OF a;
    IF NOT FOUND OR (p_pin::jsonb->>'database_id'=installation.database_id::text
        AND p_pin::jsonb->>'epoch_id'=installation.epoch_id::text
        AND p_pin::jsonb->>'operation_id'=call_value.operation_id::text) IS DISTINCT FROM true THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    UPDATE {calls}.installation SET enabled=false, quarantined=true WHERE slot=1;
    UPDATE {calls}.authorization SET enabled=false WHERE slot=1;
    -- Retain phase, timestamps, comparison and all accounting/history unchanged.
    RETURN jsonb_build_object('protocol','single-call-sql-quarantine-v1',
      'pin',p_pin,'activation','disabled','dispatch_allowed',false,'quarantined',true);
END;
$quarantine$;
ALTER FUNCTION {calls}.quarantine(text) OWNER TO {owner};
REVOKE ALL ON FUNCTION {calls}.quarantine(text) FROM PUBLIC;

CREATE FUNCTION {calls}._forward_only() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $immutable$
BEGIN
    IF TG_OP <> 'UPDATE' OR (to_jsonb(NEW) - ARRAY['enabled','phase','checkpoint_at','deadline','published_at'])
        IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['enabled','phase','checkpoint_at','deadline','published_at'])
       OR NOT ((NEW.phase = OLD.phase AND NEW.checkpoint_at IS NOT DISTINCT FROM OLD.checkpoint_at
                AND NEW.deadline IS NOT DISTINCT FROM OLD.deadline
                AND NEW.published_at IS NOT DISTINCT FROM OLD.published_at)
           OR (OLD.phase = 'staged' AND NEW.phase = 'checkpointed')
           OR (OLD.phase = 'checkpointed' AND NEW.phase = 'published'
               AND NEW.checkpoint_at = OLD.checkpoint_at AND NEW.deadline = OLD.deadline)) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    RETURN NEW;
END;
$immutable$;
ALTER FUNCTION {calls}._forward_only() OWNER TO {owner};
REVOKE ALL ON FUNCTION {calls}._forward_only() FROM PUBLIC;
CREATE TRIGGER authorization_forward_only BEFORE UPDATE OR DELETE ON {calls}.authorization
    FOR EACH ROW EXECUTE FUNCTION {calls}._forward_only();

GRANT USAGE ON SCHEMA {capture} TO {owner};
GRANT EXECUTE ON FUNCTION {capture}._capture_bound(oid, text) TO {owner};
GRANT SELECT(login_oid, login_name, tenant_id, actor_id, ends_at)
    ON {capture}.principal TO {owner};

CREATE FUNCTION {calls}._context(p_operation uuid, p_phase text) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path = pg_catalog, pg_temp SET row_security = on SET lock_timeout = '2s'
AS $context$
DECLARE
    installation record;
    call_value record;
    clinical_end timestamptz;
    clinical jsonb;
    pin_value jsonb;
    now_value timestamptz;
    end_value timestamptz;
BEGIN
    -- Fixed installation -> authorization -> clinical principal/product locks.
    -- Database name AND OID prevent casually reusing a restored/renamed clone.
    -- They do not detect rollback in the SAME database: independent retention
    -- and a reviewed restore/quarantine procedure remain mandatory.
    SELECT i.* INTO installation FROM {calls}.installation i
      JOIN pg_catalog.pg_database d ON d.oid = i.database_oid AND d.datname = i.database_name
      WHERE i.slot = 1 AND i.enabled AND NOT i.quarantined
        AND d.datname = current_database() FOR SHARE OF i;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    SELECT a.* INTO call_value FROM {calls}.authorization a
      JOIN pg_catalog.pg_roles r ON r.oid = a.custody_oid AND r.rolname = a.custody_name
      JOIN pg_catalog.pg_roles c ON c.oid = a.clinical_oid AND c.rolname = a.clinical_name
      WHERE a.slot = 1 AND a.operation_id = p_operation AND a.enabled AND a.phase = p_phase
        AND a.custody_oid <> a.clinical_oid
        AND r.rolname = session_user AND r.rolcanlogin AND NOT r.rolinherit
        AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
        AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid)
      FOR UPDATE OF a;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    pin_value := call_value.pin::jsonb;
    -- Retain the original pin format, or require the destination-bearing v2.
    -- Public-IP classification, TLS hostname association and matching kernel
    -- policy are trusted host duties; SQL never resolves a destination.
    IF (((pin_value->>'protocol' = 'prepared-single-provider-call-v1'
          AND NOT pin_value ? 'address_ipv4')
         OR (pin_value->>'protocol' = 'prepared-single-provider-call-v2'
          AND jsonb_typeof(pin_value->'address_ipv4') = 'string'
          AND pin_value->>'address_ipv4' ~ '^[0-9]+[.][0-9]+[.][0-9]+[.][0-9]+$'
          AND host((pin_value->>'address_ipv4')::inet) = pin_value->>'address_ipv4'))
        AND pin_value->>'database_id' = installation.database_id::text
        AND pin_value->>'epoch_id' = installation.epoch_id::text
        AND pin_value->>'operation_id' = p_operation::text
        AND call_value.snapshot->'binding'->>'tenant_id' = call_value.tenant_id::text
        AND call_value.snapshot->'binding'->>'request_id' = call_value.request_id)
        IS DISTINCT FROM true THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    -- Private delegation, never caller-selected identity or SET ROLE. This locks
    -- and checks the clinical principal, tenant, active user/membership, current
    -- case/policy/review and policy decisions with the existing scope function.
    clinical := {capture}._capture_bound(call_value.clinical_oid, call_value.request_id);
    SELECT p.ends_at INTO clinical_end FROM {capture}.principal p
      WHERE p.login_oid = call_value.clinical_oid AND p.login_name = call_value.clinical_name
        AND p.tenant_id = call_value.tenant_id AND p.actor_id = call_value.actor_id;
    now_value := clock_timestamp();
    end_value := least((pin_value->>'ends_at')::timestamptz, clinical_end,
                      coalesce(call_value.deadline, now_value + interval '18 seconds'));
    IF clinical_end IS NULL OR (clinical->>'tenant_id' = call_value.tenant_id::text
        AND (pin_value->>'starts_at')::timestamptz <= now_value AND now_value < end_value
        AND ((pin_value->>'ends_at')::timestamptz > (pin_value->>'starts_at')::timestamptz)
        AND ((pin_value->>'ends_at')::timestamptz <=
             (pin_value->>'starts_at')::timestamptz + interval '4 hours')) IS DISTINCT FROM true
       OR (p_phase = 'staged' AND end_value < now_value + interval '18 seconds') THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    RETURN jsonb_build_object('operation_id', p_operation, 'pin', call_value.pin,
      'pin_sha256', call_value.pin_sha256, 'snapshot', call_value.snapshot,
      'config', call_value.config, 'clinical', clinical,
      'checked_at', now_value, 'deadline', end_value);
END;
$context$;
ALTER FUNCTION {calls}._context(uuid, text) OWNER TO {owner};
REVOKE ALL ON FUNCTION {calls}._context(uuid, text) FROM PUBLIC;

CREATE FUNCTION {calls}.checkpoint(p_operation uuid) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path = pg_catalog, pg_temp SET row_security = on SET lock_timeout = '2s'
AS $checkpoint$
DECLARE context jsonb;
BEGIN
    context := {calls}._context(p_operation, 'staged');
    UPDATE {calls}.authorization SET phase = 'checkpointed',
        checkpoint_at = (context->>'checked_at')::timestamptz,
        deadline = (context->>'deadline')::timestamptz WHERE operation_id = p_operation;
    RETURN context;
END;
$checkpoint$;
ALTER FUNCTION {calls}.checkpoint(uuid) OWNER TO {owner};
REVOKE ALL ON FUNCTION {calls}.checkpoint(uuid) FROM PUBLIC;

CREATE FUNCTION {calls}.publication_context(p_operation uuid) RETURNS jsonb
LANGUAGE sql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path = pg_catalog, pg_temp SET row_security = on SET lock_timeout = '2s'
AS $publication$
    SELECT {calls}._context(p_operation, 'checkpointed');
$publication$;
ALTER FUNCTION {calls}.publication_context(uuid) OWNER TO {owner};
REVOKE ALL ON FUNCTION {calls}.publication_context(uuid) FROM PUBLIC;

-- Exactly two whole-number counts within ReportedTokenUsage's own limit.
CREATE FUNCTION {calls}._counted(p_usage jsonb) RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE SET search_path = pg_catalog, pg_temp AS $counted$
    SELECT coalesce(jsonb_typeof(p_usage) = 'object'
        AND p_usage = jsonb_build_object('origin', 'unverified-provider-report-v1',
            'input_tokens', p_usage->'input_tokens', 'output_tokens', p_usage->'output_tokens')
        AND (SELECT bool_and(CASE WHEN jsonb_typeof(v) = 'number'
                AND v::text ~ '^(0|[1-9][0-9]{{0,9}})$' THEN v::text::bigint <= 1000000000
                ELSE false END)
             FROM unnest(ARRAY[p_usage->'input_tokens', p_usage->'output_tokens']) AS counts(v)),
        false);
$counted$;
ALTER FUNCTION {calls}._counted(jsonb) OWNER TO {owner};
REVOKE ALL ON FUNCTION {calls}._counted(jsonb) FROM PUBLIC;

CREATE FUNCTION {calls}.publish(p_operation uuid, p_candidate jsonb, p_observation jsonb)
RETURNS void LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path = pg_catalog, pg_temp SET row_security = on SET lock_timeout = '2s'
AS $publish$
DECLARE context jsonb; now_value timestamptz; reported jsonb := p_observation->'reported_usage';
BEGIN
    context := {calls}._context(p_operation, 'checkpointed');
    IF (jsonb_typeof(p_candidate) = 'object' AND jsonb_typeof(p_observation) = 'object'
        AND p_candidate->'binding' = context->'snapshot'->'binding'
        AND p_candidate->>'run_id' = p_operation::text
        AND p_observation->>'response_sha256' ~ '^[a-f0-9]{{64}}$'
        AND jsonb_typeof(p_observation->'provider_run_id') = 'string'
        AND octet_length(p_observation->>'provider_run_id') BETWEEN 1 AND 200
        -- Cortex's counts have no reviewed meaning, so they must stay unknown.
        -- Claude always reports both counts. They are a report, never a cost.
        AND CASE context->'config'->>'profile'
          WHEN 'captured-one-shot-v1' THEN reported =
            '{{"origin":"unverified-provider-report-v1","input_tokens":null,"output_tokens":null}}'::jsonb
          WHEN 'bedrock-india-brief-v2' THEN {calls}._counted(reported)
          WHEN 'anthropic-synthetic-brief-v1' THEN {calls}._counted(reported)
          ELSE false END)
        IS DISTINCT FROM true THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    now_value := clock_timestamp();
    IF now_value < (context->>'checked_at')::timestamptz
       OR now_value >= (context->>'deadline')::timestamptz THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'single_call_unavailable';
    END IF;
    INSERT INTO {calls}.comparison VALUES (p_operation, p_candidate, p_observation, now_value);
    UPDATE {calls}.authorization SET phase = 'published', published_at = now_value
        WHERE operation_id = p_operation;
END;
$publish$;
ALTER FUNCTION {calls}.publish(uuid, jsonb, jsonb) OWNER TO {owner};
REVOKE ALL ON FUNCTION {calls}.publish(uuid, jsonb, jsonb) FROM PUBLIC;

-- Optional trusted API reader, staged separately and disabled by default. It
-- receives ONLY read_advisory, never custody commands or table access. HTTP
-- authentication and current clinical locks remain the API's responsibility;
-- these arguments are not proof of the browser's identity.
CREATE TABLE {calls}.reader (
    slot integer PRIMARY KEY REFERENCES {calls}.installation(slot) CHECK (slot = 1),
    login_oid oid NOT NULL UNIQUE,
    login_name name NOT NULL UNIQUE,
    enabled boolean NOT NULL DEFAULT false
);
ALTER TABLE {calls}.reader OWNER TO {owner};
REVOKE ALL ON TABLE {calls}.reader FROM PUBLIC;

CREATE FUNCTION {calls}.read_advisory(p_tenant uuid, p_actor uuid, p_request text)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER PARALLEL UNSAFE
SET search_path = pg_catalog, pg_temp SET row_security = on SET lock_timeout = '2s'
AS $read$
DECLARE result jsonb;
BEGIN
    -- One MVCC statement, no capability or clinical locks in reverse order.
    -- Reads cannot issue/observe a receipt, consume a call, or recover a reply.
    SELECT jsonb_build_object(
        'operation_id', a.operation_id, 'tenant_id', a.tenant_id, 'actor_id', a.actor_id,
        'request_id', a.request_id, 'phase', a.phase, 'snapshot', a.snapshot,
        'checkpoint_at', a.checkpoint_at, 'deadline', a.deadline,
        'published_at', a.published_at, 'candidate', c.candidate)
      INTO result FROM {calls}.installation i
      JOIN pg_catalog.pg_database d ON d.oid = i.database_oid AND d.datname = i.database_name
      JOIN {calls}.reader v ON v.slot = i.slot AND v.enabled
      JOIN pg_catalog.pg_roles r ON r.oid = v.login_oid AND r.rolname = v.login_name
      JOIN {calls}.authorization a ON a.slot = i.slot AND a.enabled
      LEFT JOIN {calls}.comparison c ON c.operation_id = a.operation_id
      WHERE i.slot = 1 AND i.enabled AND NOT i.quarantined AND d.datname = current_database()
        AND r.rolname = session_user AND r.rolcanlogin AND NOT r.rolinherit
        AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
        AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid)
        AND r.oid NOT IN (a.custody_oid, a.clinical_oid)
        AND a.tenant_id = p_tenant AND a.actor_id = p_actor AND a.request_id = p_request;
    RETURN result;
END;
$read$;
ALTER FUNCTION {calls}.read_advisory(uuid, uuid, text) OWNER TO {owner};
REVOKE ALL ON FUNCTION {calls}.read_advisory(uuid, uuid, text) FROM PUBLIC;
