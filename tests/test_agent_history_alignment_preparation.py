"""Offline correction preparation must preserve identities and reject substitutions."""

from copy import deepcopy
from uuid import UUID

import pytest

from scripts import prepare_agent_history_alignment as m


@pytest.fixture
def receipt():
    return {"installation": {
        "installation": {"slot": 1, "database_oid": 12345, "database_name": "ciq_history",
                         "store_id": str(UUID(int=1)), "enabled": False},
        "principals": [{"channel": c, "login_oid": 23456+i, "login_name": "ciq_history_"+c,
                        "enabled": False} for i,c in enumerate(("writer", "recovery", "host"))],
        "database_system_identifier": "123456789", "server_version_num": "170012",
    }}


def test_prepared_sql_uses_original_receipt_and_updates_bodies_without_dropping(receipt):
    raw = m.render(receipt)
    assert "ALTER SCHEMA ciq_history RENAME TO ciq_agent_history;" in raw
    assert raw.count("CREATE OR REPLACE FUNCTION ciq_agent_history.") == 13
    assert "DROP " not in raw and "GRANT " not in raw and "PASSWORD '" not in raw
    assert "AND p.login_oid=23456" in raw and "database_oid=12345" in raw
    assert raw.endswith("COMMIT;\n")
    assert "OR EXISTS(SELECT 1 FROM ciq_history.checkpoint)" in raw


def test_postgres_json_oid_strings_bind_the_same_original_identity(receipt):
    original = deepcopy(receipt)
    receipt['installation']['installation']['database_oid'] = '12345'
    for p in receipt['installation']['principals']:
        p['login_oid'] = str(p['login_oid'])
    assert m.render(receipt) == m.render(original)
    assert receipt['installation']['installation']['database_oid'] == '12345'


@pytest.mark.parametrize("namespace", [m.OLD, m.NEW])
def test_audit_is_read_only_and_checks_selected_body_hashes_and_grants(receipt, namespace):
    raw = m.audit(receipt, namespace)
    assert raw.startswith("BEGIN READ ONLY;\n")
    assert raw.endswith("ROLLBACK;\n")
    assert all(command not in raw for command in ("ALTER SCHEMA", "CREATE OR REPLACE",
                                                  "UPDATE ", "GRANT ", "COMMIT;"))
    assert all(digest in raw for _, digest in m.definitions(namespace).values())
    assert f"FROM {namespace}.principal" in raw
    assert "FULL JOIN actual USING (login,command)" in raw
    assert "pg_hba_file_rules" in raw
    assert "r.oid=p.login_oid" in raw


@pytest.mark.parametrize("fault", ["enabled", "other-database", "duplicate-role", "sql-name",
                                   "duplicate-oid", "bad-system-id", "other-version"])
def test_invalid_or_active_receipt_cannot_render_a_plan(receipt, fault):
    doc = deepcopy(receipt)
    item = doc['installation']
    if fault == "enabled":
        item['installation']['enabled'] = True
    elif fault == "other-database":
        item['installation']['database_name'] = "other"
    elif fault == "duplicate-role":
        item['principals'][1] = item['principals'][0]
    elif fault == "sql-name":
        item['principals'][0]['login_name'] = "ciq_history_writer'; DROP ROLE postgres; --"
    elif fault == "duplicate-oid":
        item['principals'][1]['login_oid'] = item['principals'][0]['login_oid']
    elif fault == "bad-system-id":
        item['database_system_identifier'] = "not-original"
    else:
        item['server_version_num'] = "180000"
    with pytest.raises(ValueError):
        m.render(doc)
