-- INACTIVE optional extension after history.sql. No login, grant or endpoint.
-- The independently enrolled profile must not come from a product backup.
CREATE FUNCTION {history}.connection(p_store uuid,p_channel text,p_nonce text) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp SET row_security=on SET lock_timeout='1s'
AS $connection$
DECLARE i record; r record;
BEGIN
    IF p_channel NOT IN ('writer','recovery','host') OR p_nonce !~ '^[a-f0-9]{{64}}$'
       OR p_nonce IS NULL OR p_channel IS NULL OR p_store IS NULL
       OR current_setting('transaction_isolation') <> 'read committed'
       OR current_setting('synchronous_commit') <> 'on' OR current_setting('fsync') <> 'on'
       OR current_setting('server_version_num')::integer NOT BETWEEN 170000 AND 179999
       OR NOT EXISTS (SELECT 1 FROM pg_catalog.pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
    THEN
        RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='single_call_history_connection_unavailable';
    END IF;
    SELECT d.oid,d.datname INTO STRICT i FROM {history}.installation x
      JOIN pg_catalog.pg_database d ON d.oid=x.database_oid AND d.datname=x.database_name
      WHERE x.slot=1 AND x.enabled AND x.store_id=p_store AND d.datname=current_database()
      FOR SHARE OF x;
    SELECT u.oid,u.rolname INTO STRICT r FROM {history}.principal p
      JOIN pg_catalog.pg_roles u ON u.oid=p.login_oid AND u.rolname=p.login_name
      WHERE p.channel=p_channel AND p.enabled AND u.rolname=session_user AND u.rolcanlogin
        AND NOT u.rolinherit
        AND NOT (u.rolsuper OR u.rolcreatedb OR u.rolcreaterole OR u.rolreplication OR u.rolbypassrls)
        AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m
                        WHERE m.member=u.oid OR m.roleid=u.oid) FOR SHARE OF p;
    RETURN jsonb_build_object('protocol','single-call-history-connection-v1',
      'store_id',p_store::text,'channel',p_channel,'nonce',p_nonce,
      'database_oid',i.oid::bigint,'database_name',i.datname,
      'login_oid',r.oid::bigint,'login_name',r.rolname,
      'activation','disabled','dispatch_allowed',false);
END;
$connection$;
ALTER FUNCTION {history}.connection(uuid,text,text) OWNER TO {owner};
REVOKE ALL ON FUNCTION {history}.connection(uuid,text,text) FROM PUBLIC;
