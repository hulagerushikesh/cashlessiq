-- INACTIVE optional extension AFTER history.sql and authority.sql, before clients.
-- No enrollment, grants, witness object, credentials or services are created.
-- Every command on this installation now requires its transaction envelope.
CREATE TABLE {history}.checkpoint (
    operation_id uuid PRIMARY KEY REFERENCES {history}.attempt(operation_id),
    sequence bigint NOT NULL DEFAULT 0 CHECK (sequence BETWEEN 0 AND 9223372036854775806),
    epoch text NOT NULL CHECK (epoch ~ '^[a-f0-9]{{64}}$'),
    opened_xid xid8,
    used boolean NOT NULL DEFAULT false,
    CHECK (opened_xid IS NOT NULL OR NOT used)
);
ALTER TABLE {history}.checkpoint OWNER TO {owner};
REVOKE ALL ON {history}.checkpoint FROM PUBLIC;

-- Fingerprint semantic authority/history, plus a changing commit cursor. This
-- excludes transient transaction markers and does NOT attest SQL/catalog code,
-- TLS provenance or exclude privileged writers/whole-platform live clones.
CREATE FUNCTION {history}._checkpoint_state(p_pin text,p_store uuid) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on AS $state$
DECLARE c record; state jsonb;
BEGIN
    SELECT * INTO STRICT c FROM {history}.checkpoint
      WHERE operation_id=(p_pin::jsonb->>'operation_id')::uuid;
    SELECT jsonb_build_array(
      (SELECT to_jsonb(i) FROM {history}.installation i WHERE slot=1),
      (SELECT jsonb_agg(to_jsonb(p) ORDER BY p.channel) FROM {history}.principal p),
      (SELECT to_jsonb(a) FROM {history}.attempt a WHERE pin=p_pin),
      (SELECT jsonb_agg(to_jsonb(r) ORDER BY r.sequence) FROM {history}.record r
        WHERE r.operation_id=c.operation_id),
      (SELECT to_jsonb(s) FROM {history}.consent s WHERE s.operation_id=c.operation_id),
      (SELECT to_jsonb(h) FROM {history}.host_claim h WHERE h.operation_id=c.operation_id),
      jsonb_build_array(c.sequence,c.epoch)) INTO state;
    RETURN jsonb_build_object('protocol','single-call-history-checkpoint-v1',
      'store_id',p_store::text,'pin_sha256',encode(sha256(convert_to(p_pin,'UTF8')),'hex'),
      'sequence',c.sequence,'epoch',c.epoch,
      'state_sha256',encode(sha256(convert_to(state::text,'UTF8')),'hex'),
      'activation','disabled','dispatch_allowed',false);
END;
$state$;

-- Copy the reviewed original validation under a private name. Replace _context
-- IN PLACE so cached callers keep its OID and invoke the new guard as well.
CREATE FUNCTION {history}._unwitnessed_context(p_pin text,p_store uuid,p_channel text) RETURNS void
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='1s' AS $base$
BEGIN
    IF current_setting('transaction_isolation') <> 'read committed'
       OR current_setting('synchronous_commit') <> 'on' OR current_setting('fsync') <> 'on'
       OR octet_length(p_pin) NOT BETWEEN 1 AND 4096 THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_witness_unavailable';
    END IF;
    PERFORM 1 FROM {history}.installation i
      JOIN pg_catalog.pg_database d ON d.oid=i.database_oid AND d.datname=i.database_name
      WHERE i.slot=1 AND i.enabled AND i.store_id=p_store AND d.datname=current_database()
        AND i.store_id::text <> p_pin::jsonb->>'database_id' FOR SHARE OF i;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_witness_unavailable';
    END IF;
    PERFORM 1 FROM {history}.principal p
      JOIN pg_catalog.pg_roles r ON r.oid=p.login_oid AND r.rolname=p.login_name
      WHERE p.channel=p_channel AND p.enabled AND r.rolname=session_user AND r.rolcanlogin
        AND NOT r.rolinherit
        AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
        AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m
                        WHERE m.member=r.oid OR m.roleid=r.oid) FOR SHARE OF p;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_witness_unavailable';
    END IF;
    PERFORM 1 FROM {history}.attempt a WHERE a.operation_id=(p_pin::jsonb->>'operation_id')::uuid
      AND a.pin=p_pin AND a.enabled FOR UPDATE OF a;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_witness_unavailable';
    END IF;
END;
$base$;
CREATE OR REPLACE FUNCTION {history}._context(p_pin text,p_store uuid,p_channel text) RETURNS void
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='1s' AS $context$
BEGIN
    PERFORM {history}._unwitnessed_context(p_pin,p_store,p_channel);
    UPDATE {history}.checkpoint SET used=true
      WHERE operation_id=(p_pin::jsonb->>'operation_id')::uuid
        AND opened_xid=pg_current_xact_id() AND NOT used;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_witness_unavailable';
    END IF;
END;
$context$;

CREATE FUNCTION {history}.checkpoint_open(p_pin text,p_store uuid,p_channel text,
                                        p_sequence bigint,p_epoch text) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='1s' AS $open$
BEGIN
    IF p_channel NOT IN ('writer','recovery','host') OR p_channel IS NULL THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_witness_unavailable';
    END IF;
    PERFORM {history}._unwitnessed_context(p_pin,p_store,p_channel);
    -- Hold shared configuration/consent stable through this transaction. These
    -- locks don't replace the external denial required BEFORE administrative edits.
    PERFORM 1 FROM {history}.principal FOR SHARE;
    PERFORM 1 FROM {history}.consent
      WHERE operation_id=(p_pin::jsonb->>'operation_id')::uuid FOR SHARE;
    UPDATE {history}.checkpoint SET opened_xid=pg_current_xact_id()
      WHERE operation_id=(p_pin::jsonb->>'operation_id')::uuid
        AND sequence=p_sequence AND epoch=p_epoch AND opened_xid IS NULL AND NOT used;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_witness_unavailable';
    END IF;
    RETURN {history}._checkpoint_state(p_pin,p_store);
END;
$open$;

CREATE FUNCTION {history}.checkpoint_close(p_pin text,p_store uuid,p_channel text,
    p_sequence bigint,p_epoch text,p_next text) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='1s' AS $close$
BEGIN
    PERFORM {history}._unwitnessed_context(p_pin,p_store,p_channel);
    IF p_next IS NULL OR p_next !~ '^[a-f0-9]{{64}}$' OR p_next=p_epoch THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_witness_unavailable';
    END IF;
    UPDATE {history}.checkpoint SET sequence=sequence+1,epoch=p_next,opened_xid=NULL,used=false
      WHERE operation_id=(p_pin::jsonb->>'operation_id')::uuid
        AND sequence=p_sequence AND epoch=p_epoch AND opened_xid=pg_current_xact_id() AND used;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_witness_unavailable';
    END IF;
    RETURN {history}._checkpoint_state(p_pin,p_store);
END;
$close$;
ALTER FUNCTION {history}._checkpoint_state(text,uuid) OWNER TO {owner};
ALTER FUNCTION {history}._unwitnessed_context(text,uuid,text) OWNER TO {owner};
ALTER FUNCTION {history}._context(text,uuid,text) OWNER TO {owner};
ALTER FUNCTION {history}.checkpoint_open(text,uuid,text,bigint,text) OWNER TO {owner};
ALTER FUNCTION {history}.checkpoint_close(text,uuid,text,bigint,text,text) OWNER TO {owner};
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA {history} FROM PUBLIC;
-- Restricted channels need only their original command plus checkpoint_open/
-- checkpoint_close. NEVER grant _unwitnessed_context or _checkpoint_state.
-- The trusted envelope authenticates the outside CAS BEFORE SQL. SQL alone cannot
-- establish that external event. No raw connection may bypass the reviewed entry.
-- An unclosed transaction deliberately leaves a committed opened_xid unusable;
-- external pending additionally prevents automatic recovery/re-enrollment.
