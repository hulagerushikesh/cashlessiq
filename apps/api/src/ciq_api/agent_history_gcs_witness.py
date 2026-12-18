"""Prepared authenticated GCS current-object CAS; no bucket/object provisioning.

Protected CA/profile and OAuth acquisition must precede this adapter under the
original enclosing boundary. No ADC, environment, proxy, retry, redirect, cache,
historical generation selection or missing-object bootstrap is used here.
"""

import hashlib
import http.client
import json
import os
import re
import ssl
from contextlib import suppress
from dataclasses import dataclass, replace
from urllib.parse import quote, urlencode
from uuid import UUID

from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_witness import (
    VersionedWitnessHead,
    WitnessHead,
    digest,
    require,
)

ERROR = "single_call_history_gcs_witness_unavailable"
HOST = "storage.googleapis.com"
FIELDS = "bucket,name,generation,metageneration,cacheControl,metadata"
MAX_REPLY = 8192


@dataclass(frozen=True, repr=False)
class GCSWitnessProfile:
    bucket: str
    store_id: UUID
    pin_sha256: str
    ca_sha256: str

    def validate(self):
        require(type(self.bucket) is str
                and re.fullmatch(r"[a-z][a-z0-9-]{1,61}[a-z0-9]", self.bucket)
                and type(self.store_id) is UUID and self.store_id.int != 0)
        digest(self.pin_sha256)
        digest(self.ca_sha256)

    @property
    def key(self):
        return f"history/{self.store_id}/{self.pin_sha256}.json"


class GCSHistoryWitness:
    """One original process, fresh short-lived OAuth per request, exact CAS ACKs.

    A protected independent administrator must create the initial current object
    from an exclusive enrolled SQL snapshot. Missing/denied/pending state is never
    automatically replaced. Close releases references, not a remote denial.
    """

    def __init__(self, profile, *, ca_pem, access_token):
        require(type(profile) is GCSWitnessProfile)
        profile.validate()
        require(type(ca_pem) is bytes and 1 <= len(ca_pem) <= 262144
                and hashlib.sha256(ca_pem).hexdigest() == profile.ca_sha256
                and callable(access_token))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_verify_locations(cadata=ca_pem.decode("ascii"))
        self._profile, self._context, self._token = profile, context, access_token
        self._pid, self._fenced = os.getpid(), False
        self._connection = None

    def _disconnect(self):
        connection, self._connection = self._connection, None
        if connection is not None:
            connection.close()

    def _fence(self):
        self._fenced = True
        # A fork must not operate on an inherited original transport.
        if os.getpid() == self._pid:
            with suppress(Exception):
                self._disconnect()

    def _request(self, method, path, body=None, content_type=None):
        try:
            require(os.getpid() == self._pid and not self._fenced)
            token = self._token()
            require(type(token) is str and 16 <= len(token) <= 8192
                    and re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", token))
            # Reuse only a transport whose previous response was completely
            # consumed. Every request still gets a fresh OAuth check and makes
            # a real current-object read or conditional write. A failed or
            # silently disconnected connection is terminal; no retry/replay.
            if self._connection is None:
                self._connection = http.client.HTTPSConnection(
                    HOST, timeout=2, context=self._context
                )
            else:
                require(self._connection.sock is not None)
            connection = self._connection
            headers = {"Authorization": "Bearer " + token, "Cache-Control": "no-store",
                       "Accept": "application/json", "Accept-Encoding": "identity"}
            if content_type is not None:
                headers["Content-Type"] = content_type
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            require(response.status == 200
                    and response.getheader("Content-Type", "").split(";")[0] == "application/json"
                    and response.getheader("Content-Encoding", "identity") == "identity")
            raw = response.read(MAX_REPLY+1)
            require(len(raw) <= MAX_REPLY and response.isclosed())
            # Reject duplicate JSON keys as well as alternate/extra metadata.
            def pairs(items):
                answer = {}
                for key, value in items:
                    require(key not in answer)
                    answer[key] = value
                return answer
            answer = json.loads(raw, object_pairs_hook=pairs)
            if response.will_close:
                # A server-requested close after a complete acknowledged reply
                # permits a new transport for a subsequent distinct command.
                self._disconnect()
            else:
                require(connection.sock is not None)
            return answer
        except BaseException as error:
            self._fence()
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def _answer(self, answer):
        p = self._profile
        require(type(answer) is dict and set(answer) == set(FIELDS.split(","))
                and answer["bucket"] == p.bucket and answer["name"] == p.key
                and answer["cacheControl"] == "no-store"
                and type(answer["generation"]) is str
                and re.fullmatch(r"[1-9][0-9]{0,19}", answer["generation"])
                and type(answer["metageneration"]) is str
                and re.fullmatch(r"[1-9][0-9]{0,19}", answer["metageneration"])
                and type(answer["metadata"]) is dict
                and set(answer["metadata"]) == {"checkpoint"})
        raw = answer["metadata"]["checkpoint"]
        require(type(raw) is str and len(raw.encode()) <= 2048)
        head = WitnessHead.parse(json.loads(raw))
        require(canonical_json(head.document()) == raw
                and head.store_id == p.store_id and head.pin_sha256 == p.pin_sha256)
        result = VersionedWitnessHead(int(answer["generation"]), head,
                                       int(answer["metageneration"]))
        result.validate()
        return result

    def read(self):
        try:
            p = self._profile
            path = f"/storage/v1/b/{p.bucket}/o/{quote(p.key, safe='')}?" + urlencode(
                {"fields": FIELDS})
            return self._answer(self._request("GET", path))
        except BaseException as error:
            self._fence()
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def replace(self, original, head):
        try:
            require(type(original) is VersionedWitnessHead and type(head) is WitnessHead)
            original.validate()
            head.validate()
            before = original.head
            require(head.store_id == self._profile.store_id
                    and head.pin_sha256 == self._profile.pin_sha256
                    and before.store_id == head.store_id and before.pin_sha256 == head.pin_sha256)
            if head.status == "denied":
                require(head == replace(before, status="denied", reservation=None))
            elif head.status == "pending":
                require(before.status == "ready"
                        and head == replace(before, status="pending", reservation=head.reservation))
            else:
                require(before.status == "pending" and head.sequence == before.sequence+1
                        and head.epoch != before.epoch)
            raw = canonical_json(head.document())
            metadata = canonical_json({"name": self._profile.key, "cacheControl": "no-store",
                                       "metadata": {"checkpoint": raw}})
            boundary = "ciq-witness-" + hashlib.sha256(metadata.encode()).hexdigest()
            body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
                    f"{metadata}\r\n--{boundary}\r\nContent-Type: application/octet-stream\r\n"
                    f"\r\n\r\n--{boundary}--\r\n").encode()
            path = f"/upload/storage/v1/b/{self._profile.bucket}/o?" + urlencode({
                "uploadType": "multipart", "ifGenerationMatch": str(original.generation),
                "ifMetagenerationMatch": str(original.metageneration),
                "fields": FIELDS})
            result = self._answer(self._request("POST", path, body,
                "multipart/related; boundary=" + boundary))
            require(result.generation != original.generation and result.head == head)
            return result
        except BaseException as error:
            self._fence()
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def close(self):
        require(os.getpid() == self._pid)
        self._fenced = True
        try:
            self._disconnect()  # External manager bounds this call too.
        finally:
            self._token = self._context = None
        return False
