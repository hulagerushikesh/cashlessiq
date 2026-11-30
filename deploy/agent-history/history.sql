-- INACTIVE REVIEW TEMPLATE, not a product migration or provisioning script.
-- Install ONLY in a separately administered database outside product restore /
-- backup scope. No role, endpoint, consent or dispatch authority is provisioned.
CREATE ROLE {owner} NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA {history} AUTHORIZATION {owner};
REVOKE ALL ON SCHEMA {history} FROM PUBLIC;

CREATE TABLE {history}.installation (
    slot integer PRIMARY KEY CHECK (slot=1),
    database_oid oid NOT NULL,
    database_name name NOT NULL,
    store_id uuid NOT NULL UNIQUE,
    enabled boolean NOT NULL DEFAULT false
);
CREATE TABLE {history}.principal (
    channel text PRIMARY KEY CHECK (channel IN ('writer','recovery','host')),
    login_oid oid NOT NULL UNIQUE,
    login_name name NOT NULL UNIQUE,
    enabled boolean NOT NULL DEFAULT false
);
CREATE TABLE {history}.attempt (
    operation_id uuid PRIMARY KEY,
    pin text NOT NULL UNIQUE CHECK (octet_length(pin) BETWEEN 1 AND 4096),
    enabled boolean NOT NULL DEFAULT false,
    fenced boolean NOT NULL DEFAULT false,
    sequence integer NOT NULL DEFAULT 0 CHECK (sequence BETWEEN 0 AND 3),
    head_sha256 text CHECK (head_sha256 ~ '^[a-f0-9]{{64}}$'),
    CHECK ((sequence=0) = (head_sha256 IS NULL))
);
CREATE TABLE {history}.record (
    operation_id uuid NOT NULL REFERENCES {history}.attempt(operation_id),
    sequence integer NOT NULL CHECK (sequence BETWEEN 1 AND 3),
    raw text NOT NULL CHECK (octet_length(raw) BETWEEN 1 AND 4096),
    sha256 text NOT NULL CHECK (sha256 ~ '^[a-f0-9]{{64}}$'),
    PRIMARY KEY(operation_id,sequence),
    UNIQUE(operation_id,sha256)
);
ALTER TABLE {history}.installation OWNER TO {owner};
ALTER TABLE {history}.principal OWNER TO {owner};
ALTER TABLE {history}.attempt OWNER TO {owner};
ALTER TABLE {history}.record OWNER TO {owner};
REVOKE ALL ON ALL TABLES IN SCHEMA {history} FROM PUBLIC;

CREATE FUNCTION {history}._attempt_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $guard$
BEGIN
    IF TG_OP <> 'UPDATE'
       OR NEW.operation_id IS DISTINCT FROM OLD.operation_id OR NEW.pin IS DISTINCT FROM OLD.pin
       OR (OLD.fenced AND to_jsonb(NEW) IS DISTINCT FROM to_jsonb(OLD))
       OR NOT ((NEW.sequence=OLD.sequence AND NEW.head_sha256 IS NOT DISTINCT FROM OLD.head_sha256)
            OR (NOT NEW.fenced AND NEW.sequence=OLD.sequence+1 AND NEW.head_sha256 IS NOT NULL)) THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER attempt_guard BEFORE UPDATE OR DELETE ON {history}.attempt
    FOR EACH ROW EXECUTE FUNCTION {history}._attempt_guard();
CREATE FUNCTION {history}._record_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $immutable$
BEGIN
    RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
END;
$immutable$;
CREATE TRIGGER record_guard BEFORE UPDATE OR DELETE ON {history}.record
    FOR EACH ROW EXECUTE FUNCTION {history}._record_guard();

CREATE FUNCTION {history}._context(p_pin text,p_store uuid,p_channel text) RETURNS void
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='2s'
AS $context$
BEGIN
    -- Fresh transaction, not a caller-retained REPEATABLE READ / SERIALIZABLE snapshot.
    -- on/fsync are local commit requirements, not replication or disaster-proof custody.
    IF current_setting('transaction_isolation') <> 'read committed'
       OR current_setting('synchronous_commit') <> 'on' OR current_setting('fsync') <> 'on'
       OR octet_length(p_pin) NOT BETWEEN 1 AND 4096 THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
    END IF;
    PERFORM 1 FROM {history}.installation i
      JOIN pg_catalog.pg_database d ON d.oid=i.database_oid AND d.datname=i.database_name
      WHERE i.slot=1 AND i.enabled AND i.store_id=p_store AND d.datname=current_database()
        AND i.store_id::text <> p_pin::jsonb->>'database_id' FOR SHARE OF i;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
    END IF;
    PERFORM 1 FROM {history}.principal p
      JOIN pg_catalog.pg_roles r ON r.oid=p.login_oid AND r.rolname=p.login_name
      WHERE p.channel=p_channel AND p.enabled AND r.rolname=session_user AND r.rolcanlogin
        AND NOT r.rolinherit
        AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
        AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m
                        WHERE m.member=r.oid OR m.roleid=r.oid) FOR SHARE OF p;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
    END IF;
    PERFORM 1 FROM {history}.attempt a WHERE a.operation_id=(p_pin::jsonb->>'operation_id')::uuid
      AND a.pin=p_pin AND a.enabled FOR UPDATE OF a;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
    END IF;
END;
$context$;

CREATE FUNCTION {history}.append(p_pin text,p_store uuid,p_previous text,p_record text) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='2s'
AS $append$
DECLARE a record; value jsonb; prior jsonb; hash text; expected_phase text;
BEGIN
    PERFORM {history}._context(p_pin,p_store,'writer');
    SELECT * INTO STRICT a FROM {history}.attempt WHERE pin=p_pin;
    IF a.fenced OR a.sequence=3 OR a.head_sha256 IS DISTINCT FROM p_previous
       OR octet_length(p_record) NOT BETWEEN 1 AND 4096 THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
    END IF;
    value := p_record::jsonb;
    expected_phase := (ARRAY['ready','issued','observed'])[a.sequence+1];
    -- Trusted Python validates exact canonical bytes and the complete private
    -- record. SQL additionally enforces full-pin association and forward history.
    IF (jsonb_typeof(value)='object' AND value->>'protocol'='single-call-retained-history-v1'
        AND value->>'activation'='disabled' AND value->>'phase'=expected_phase
        AND value->>'pin_sha256'=encode(sha256(convert_to(p_pin,'UTF8')),'hex')
        AND value->'uncertain_units'=p_pin::jsonb->'reserved_units'
        AND value ?& ARRAY['issued_at','response_sha256','provider_run_id_sha256','reported_usage']
        AND value - ARRAY['protocol','activation','phase','pin_sha256','uncertain_units',
                          'issued_at','response_sha256','provider_run_id_sha256','reported_usage']='{{}}'::jsonb)
        IS DISTINCT FROM true THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
    END IF;
    IF expected_phase='ready' THEN
        IF (value->'issued_at'='null'::jsonb AND value->'response_sha256'='null'::jsonb
            AND value->'provider_run_id_sha256'='null'::jsonb AND value->'reported_usage'='null'::jsonb)
            IS DISTINCT FROM true THEN
            RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
        END IF;
    ELSE
        IF (jsonb_typeof(value->'issued_at')='string'
            AND (value->>'issued_at')::timestamptz >= (p_pin::jsonb->>'starts_at')::timestamptz
            AND (value->>'issued_at')::timestamptz < (p_pin::jsonb->>'ends_at')::timestamptz)
            IS DISTINCT FROM true THEN
            RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
        END IF;
        IF expected_phase='issued' THEN
            IF (value->'response_sha256'='null'::jsonb AND value->'provider_run_id_sha256'='null'::jsonb
                AND value->'reported_usage'='null'::jsonb) IS DISTINCT FROM true THEN
                RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
            END IF;
        ELSE
            SELECT raw::jsonb INTO STRICT prior FROM {history}.record
              WHERE operation_id=a.operation_id AND sequence=a.sequence;
            IF (value->'issued_at'=prior->'issued_at'
                AND value->>'response_sha256' ~ '^[a-f0-9]{{64}}$'
                AND value->>'provider_run_id_sha256' ~ '^[a-f0-9]{{64}}$'
                AND jsonb_typeof(value->'reported_usage')='object') IS DISTINCT FROM true THEN
                RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
            END IF;
        END IF;
    END IF;
    hash := encode(sha256(convert_to(p_record,'UTF8')),'hex');
    INSERT INTO {history}.record VALUES(a.operation_id,a.sequence+1,p_record,hash);
    UPDATE {history}.attempt SET sequence=a.sequence+1,head_sha256=hash WHERE pin=p_pin;
    RETURN jsonb_build_object('protocol','single-call-history-append-v1','store_id',p_store::text,
      'pin_sha256',encode(sha256(convert_to(p_pin,'UTF8')),'hex'),
      'sequence',a.sequence+1,'record_sha256',hash,'activation','disabled','dispatch_allowed',false);
END;
$append$;

CREATE FUNCTION {history}.fence(p_pin text,p_store uuid) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='2s'
AS $fence$
BEGIN
    PERFORM {history}._context(p_pin,p_store,'recovery');
    -- This commits even when no baseline exists. A later failed latest() read
    -- cannot erase denial. No prepared command clears or advances a fenced row.
    UPDATE {history}.attempt SET fenced=true WHERE pin=p_pin;
    RETURN jsonb_build_object('protocol','single-call-history-fence-v1','store_id',p_store::text,
      'pin_sha256',encode(sha256(convert_to(p_pin,'UTF8')),'hex'),
      'fenced',true,'activation','disabled','dispatch_allowed',false);
END;
$fence$;

CREATE FUNCTION {history}.latest(p_pin text,p_store uuid) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='2s'
AS $latest$
DECLARE a record; item record;
BEGIN
    PERFORM {history}._context(p_pin,p_store,'recovery');
    SELECT * INTO STRICT a FROM {history}.attempt WHERE pin=p_pin;
    IF NOT a.fenced OR a.sequence=0 THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_store_unavailable';
    END IF;
    SELECT * INTO STRICT item FROM {history}.record
      WHERE operation_id=a.operation_id AND sequence=a.sequence AND sha256=a.head_sha256;
    RETURN jsonb_build_object('protocol','single-call-history-head-v1','store_id',p_store::text,
      'pin_sha256',encode(sha256(convert_to(p_pin,'UTF8')),'hex'),
      'sequence',a.sequence,'record',item.raw,'record_sha256',item.sha256,
      'fenced',true,'activation','disabled','dispatch_allowed',false);
END;
$latest$;

ALTER FUNCTION {history}._attempt_guard() OWNER TO {owner};
ALTER FUNCTION {history}._record_guard() OWNER TO {owner};
ALTER FUNCTION {history}._context(text,uuid,text) OWNER TO {owner};
ALTER FUNCTION {history}.append(text,uuid,text,text) OWNER TO {owner};
ALTER FUNCTION {history}.fence(text,uuid) OWNER TO {owner};
ALTER FUNCTION {history}.latest(text,uuid) OWNER TO {owner};
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA {history} FROM PUBLIC;
-- No login/CONNECT/schema/command/table grants, enabled rows, migrations or
-- cross-database links are installed. Provision and authenticate both endpoints
-- separately; a second schema in the product database is NOT independent custody.
