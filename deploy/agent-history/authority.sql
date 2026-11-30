-- INACTIVE extension of history.sql. No logins, grants, consent or activation.
-- This store must survive product/host restores under separate administration.
CREATE TABLE {history}.consent (
    operation_id uuid PRIMARY KEY REFERENCES {history}.attempt(operation_id),
    enabled boolean NOT NULL DEFAULT false
);
CREATE TABLE {history}.host_claim (
    operation_id uuid PRIMARY KEY REFERENCES {history}.attempt(operation_id),
    capability_sha256 text NOT NULL CHECK (capability_sha256 ~ '^[a-f0-9]{{64}}$'),
    claimed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
ALTER TABLE {history}.consent OWNER TO {owner};
ALTER TABLE {history}.host_claim OWNER TO {owner};
REVOKE ALL ON {history}.consent,{history}.host_claim FROM PUBLIC;
CREATE TRIGGER host_claim_guard BEFORE UPDATE OR DELETE ON {history}.host_claim
    FOR EACH ROW EXECUTE FUNCTION {history}._record_guard();

CREATE FUNCTION {history}.host(p_pin text,p_store uuid,p_capability text,
                              p_nonce text,p_action text) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='2s'
AS $host$
DECLARE a record; c record; hash text; status text; approved boolean; now_at timestamptz;
BEGIN
    PERFORM {history}._context(p_pin,p_store,'host');
    IF (p_capability ~ '^[a-f0-9]{{64}}$' AND p_nonce ~ '^[a-f0-9]{{64}}$'
        AND p_action IN ('claim','check','retire')) IS DISTINCT FROM true THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_host_authority_unavailable';
    END IF;
    SELECT * INTO STRICT a FROM {history}.attempt WHERE pin=p_pin;
    SELECT * INTO c FROM {history}.host_claim WHERE operation_id=a.operation_id;
    hash := encode(sha256(convert_to(p_capability,'UTF8')),'hex');
    now_at := clock_timestamp();
    -- Share-lock consent through COMMIT: a committed revocation is seen by the
    -- next fresh command. This cannot retract a START already authorized.
    SELECT enabled INTO approved FROM {history}.consent
      WHERE operation_id=a.operation_id FOR SHARE;
    approved := coalesce(approved,false)
      AND p_pin::jsonb->>'protocol'='prepared-single-provider-call-v2'
      AND now_at >= (p_pin::jsonb->>'starts_at')::timestamptz
      AND now_at < (p_pin::jsonb->>'ends_at')::timestamptz;
    IF a.fenced THEN
        status := 'recovery';
    ELSIF p_action='retire' THEN
        UPDATE {history}.attempt SET fenced=true WHERE operation_id=a.operation_id;
        status := 'retired';
    ELSIF (p_action='claim' AND c.operation_id IS NOT NULL)
       OR (p_action='check' AND (c.operation_id IS NULL OR c.capability_sha256<>hash)) THEN
        -- EVERY repeated claim, even the same capability, is a new/uncertain
        -- host. Return (do not raise) so the terminal denial actually commits.
        UPDATE {history}.attempt SET fenced=true WHERE operation_id=a.operation_id;
        status := 'recovery';
    ELSIF approved IS DISTINCT FROM true THEN
        IF c.operation_id IS NOT NULL THEN
            UPDATE {history}.attempt SET fenced=true WHERE operation_id=a.operation_id;
        END IF;
        status := 'denied';
    ELSIF p_action='claim' THEN
        IF a.sequence<>1 OR (p_pin::jsonb->>'ends_at')::timestamptz-now_at < interval '18 seconds' THEN
            UPDATE {history}.attempt SET fenced=true WHERE operation_id=a.operation_id;
            status := 'recovery';
        ELSE
            INSERT INTO {history}.host_claim(operation_id,capability_sha256)
                VALUES(a.operation_id,hash);
            status := 'fresh';
        END IF;
    ELSE
        status := 'fresh';
    END IF;
    RETURN jsonb_build_object('protocol','single-call-host-authority-v1',
      'store_id',p_store::text,'pin_sha256',encode(sha256(convert_to(p_pin,'UTF8')),'hex'),
      'capability_sha256',hash,'nonce',p_nonce,'action',p_action,'status',status,
      'activation','disabled','dispatch_allowed',false);
END;
$host$;
ALTER FUNCTION {history}.host(text,uuid,text,text,text) OWNER TO {owner};
REVOKE ALL ON FUNCTION {history}.host(text,uuid,text,text,text) FROM PUBLIC;
-- Only the separately enrolled host principal may receive EXECUTE. The host
-- receives no writer/recovery/table grants and cannot enroll or enable consent.
-- No claim capability is stored on the host's disk or in product backups.
