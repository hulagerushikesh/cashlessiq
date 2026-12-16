-- INACTIVE after history.sql + connection.sql; no role, grant or credential mint.
-- The separate operator pre-issues passwords with this exact VALID UNTIL.
CREATE FUNCTION {history}.credential_lease(p_store uuid,p_channel text,p_nonce text,
                                         p_expires bigint) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='1s'
AS $lease$
DECLARE identity jsonb; expires timestamptz; now_at timestamptz;
BEGIN
    identity := {history}.connection(p_store,p_channel,p_nonce);
    SELECT rolvaliduntil INTO STRICT expires FROM pg_catalog.pg_roles WHERE rolname=session_user;
    now_at := clock_timestamp();
    IF (p_expires IS NOT NULL AND p_expires BETWEEN 1 AND 253402300799
        AND expires=to_timestamp(p_expires) AND isfinite(expires)
        AND expires-now_at BETWEEN interval '45 seconds' AND interval '120 seconds')
        IS DISTINCT FROM true THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_credential_lease_unavailable';
    END IF;
    RETURN (identity - 'protocol') || jsonb_build_object(
        'protocol','single-call-history-credential-lease-v1','expires_at',p_expires);
END;
$lease$;
ALTER FUNCTION {history}.credential_lease(uuid,text,text,bigint) OWNER TO {owner};
REVOKE ALL ON FUNCTION {history}.credential_lease(uuid,text,text,bigint) FROM PUBLIC;
-- Grant only this exact function to the existing three independently enrolled
-- runtime principals. It has no role/consent/claim/checkpoint mutation authority.
