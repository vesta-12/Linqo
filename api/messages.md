# Message and function contracts

Contract revision **1.1** (2026-12-16), [team agreement recorded on December 17](../docs/team_contract.md#agreement-register). Wire schema and CSV remain **1.0**.
Revision 1.0 assigned three attempts to both consumers. Integration commit e368448 extended report retries to survive longer dependency outages. This correction records the existing behavior. It changes retry timing expectations only, with no new queue, field, event version or client migration.
Public API version: **1.1.0**, [OpenAPI](openapi.yaml). Student A owns broker topology and producers; Student B owns consumers, persistence and the function. Both must review interface changes; Student C reviews observability and integration checks. All three must agree before dependent code.

## Transport and topology

AMQP 0-9-1 over the private Compose network. UTF-8 JSON, `content_type=application/json`, persistent delivery mode 2; `message_id=event_id`, `correlation_id` equals the envelope value. Payload maximum: 16 KiB. No original URLs, IP addresses, user agents, credentials or other personal data in click events.

| Exchange | Type | Queue | Binding/routing key | Consumer |
|---|---|---|---|---|
| `linqo.events.v1` | durable direct | `linqo.clicks.v1` (durable classic) | `click.recorded` | Analytics worker |
| `linqo.events.v1` | durable direct | `linqo.reports.v1` (durable classic) | `report.requested` | Report worker in the same worker service |
| `linqo.dead.v1` | durable direct | `linqo.dead.v1` (durable classic) | `invalid`, `conflict`, `retry_exhausted` | Manual investigation only |
| `linqo.probes.v1` | durable direct | `linqo.probes.v1` (durable classic) | `probe` | Probe consumer; isolated from business events |

Student A declares exchanges, queues and bindings idempotently before producers become ready. Student B verifies the agreed topology without changing its meaning. Broker uses a persistent volume. A single RabbitMQ node and classic queues are deliberate deadline limits, not broker high availability. Queues are not exclusive or auto-delete.

Publish with `mandatory=true` and publisher confirmations, with a two-second timeout inside the five-second API request deadline. An unroutable return or negative confirm is a failed publication. A timeout/disconnect has an unknown outcome: reuse the original event identifier on transport retry. A broker confirmation does not mean the worker has processed the event.

## Envelope and semantic rules

All identifiers are canonical lowercase UUIDv4, except the eight-character case-sensitive ASCII link code. All timestamps are RFC 3339 UTC with `Z`, optional 1–6 fractional digits. `occurred_at` is event creation time and is immutable across retries. `correlation_id` comes from the first API request and is propagated. JSON schemas below use Draft 2020-12; format assertions and the semantic rules here are part of the contract.

- `click.recorded`: `occurred_at == payload.clicked_at`; the API allocates one `event_id` per HTTP redirect request. Broker retries reuse it. Separate HTTP requests are separate clicks, even after an ambiguous 503 or lost redirect.
- `report.requested`: `event_id == payload.job_id`; `occurred_at == payload.requested_at`. Store the original envelope with the durable job so reconciliation republishes identical business content and identifiers.
- `report.generate`: `event_id == payload.job_id`; `occurred_at` and correlation remain those of the original report request. Invoke only using the frozen snapshot persisted in that job.
- Snapshot daily dates are unique, ascending UTC dates; their nonnegative counts sum to `total_clicks`. `snapshot.code` must equal the durable job's code. The 10,000-day limit is an explicit prototype bound; do not silently truncate data beyond it. An oversized snapshot is a nonretryable report failure.
- `snapshot_hash` is SHA-256 of the snapshot's UTF-8 JSON with sorted object keys, compact separators, unescaped non-ASCII characters, no trailing newline and no floating-point values. This contract only uses integers and ASCII date/code strings in snapshots.

## Click idempotency and atomicity

Use MongoDB replica-set transactions, primary read preference, snapshot read concern and majority commit write concern. Precreate collections and indexes. In one transaction:

1. Insert `processed_clicks` with `_id=event_id`, immutable canonical event content/hash and processed timestamp.
2. Increment `link_totals` for that code and `daily_counts` for `(code, UTC clicked_at date)`.
3. Commit all writes together before acknowledging the RabbitMQ message.

The unique `_id` serializes duplicate events. A duplicate insert aborts that transaction; outside the aborted transaction, compare the already committed event. Identical content is a durable no-op and can be acknowledged. A reused ID with different content is a conflict and is quarantined. Retry write conflicts/ambiguous transaction commits using the driver's transaction rules; do not rerun an external side effect inside the transaction callback. A committed counter increment and an uncommitted deduplication record must never occur separately.

Validate that the link exists; an unknown code is quarantined rather than creating phantom analytics. Keep deduplication records without TTL for this project; deleting them while old events can be replayed would permit double counting. Do not keep an unbounded event ID array in one link document. Analytics and report snapshots read totals and daily counts from one database snapshot.

## Delivery, retries and dead letters

Delivery is **at least once**, with idempotent business effects where specified; exactly-once delivery is not claimed. Manual acknowledgments only. Prefetch: 10 clicks and 1 report per consumer; never block the AMQP heartbeat during processing.

| Consumer | Maximum processing attempts | Delays in seconds | Scope |
|---|---:|---|---|
| Click | 3 | 1, 2 | One delivery while a writable primary exists |
| Report | 6 | 1, 5, 15, 30, 60 | One acquired lease on a delivery |

The first attempt is included. Neither budget caps the lifetime of a logical job. Driver transaction retries are internal. For a click storage error without a writable primary the consumer closes the connection without ACK or DLQ and backs off from one second to at most 15 seconds. A redelivery can start a new budget.

A report has up to 111 seconds of scheduled waits plus operation time. A socket timeout (15 s), invocation deadline (20 s), object check deadline (10 s), non-422 transport failures, invalid success responses and byte mismatches are retryable. Permanent snapshot or invocation validation errors (including HTTP 422) record REPORT_PROCESSING_FAILED and ACK after the durable failure, without DLQ. Lease loss aborts the stale attempt without ACK. Other transient failures exhaust to REPORT_RETRY_EXHAUSTED and require confirmed quarantine. A terminal duplicate of this last class repeats the transfer to cover a crash before confirm or ACK. A duplicate of any other durable terminal result simply ACKs. The cumulative processing_attempts field counts recorded attempts across claims, not guaranteed external calls. On exhaustion, the report DLQ header `linqo_attempts` counts attempts in the current claim. A terminal redelivery uses the stored cumulative count if it is a positive integer and falls back to six otherwise. Counts can therefore differ for the same job. Correlate by event ID. A failed attempt to save terminal state leaves the delivery unacknowledged.

For invalid/unsupported messages, conflicting identities or exhausted attempts, explicitly republish the original message to `linqo.dead.v1`, with persistent delivery, mandatory routing, publisher confirmation and sanitized failure metadata in headers (`linqo_reason`, `linqo_attempts`, `linqo_failed_at`, `linqo_original_routing_key`). **Only after that confirm** may the original delivery be acknowledged as quarantined. This is a confirmed dead-letter transfer, not reliance on classic-queue automatic DLX forwarding. A crash between transfer and acknowledgment can duplicate the dead letter; use event_id for investigation. If the dead-letter transfer is unavailable, retain the original unacknowledged and reconnect/back off; do not discard it.

For a valid report, durably record terminal `failed` state before acknowledging its exhausted delivery. If MongoDB is unavailable, leave it retryable/unacknowledged until the state can be saved. Malformed envelopes without an attributable valid job ID are quarantined without modifying arbitrary jobs. DLQ messages are never treated as successfully processed business results, never auto-purged, and manual replay is logged.

Unknown versions, event types, extra fields, invalid UUIDs/codes and malformed/oversized JSON are invalid messages. Reject nonfinite numbers. Do not deserialize executable objects. Log safe IDs and reason codes, not secrets or the entire original URL.

## Report acceptance, state and reconciliation

`Idempotency-Key` is required on report creation and is a canonical UUIDv4, globally unique across report creation for every link. A unique index on this key and a canonical fingerprint of `(code, format)` resolve concurrent API requests. Same key/content returns the same job; another code with that key returns 409. Body format is CSV only; invalid format is 422 before acceptance. Retain the key/job binding for the project's lifetime.

The API saves a new `pending` job and its original event with majority durability before publication. It then confirms broker publication and records acceptance durably without resetting an advanced lifecycle state. Only then return 202. If any stage is uncertain, return 503; a job may still exist or finish. Client retries must reuse the key. Replays of durably accepted jobs return the same acceptance receipt with current `served_by`; the status endpoint is authoritative even for completed/failed jobs.

Worker reconciliation runs at startup and waits ten seconds between passes. Recover up to 100 expired leases, then select up to 100 oldest pending jobs at least 30 seconds old. Republish the original envelope with confirmation. After confirm, mark republished_at only on a still-pending job, throttling subsequent scans for five minutes. Lease recovery clears the throttle. A failed marker write can produce another delivery. Reconciliation may leave accepted_at null, so a later same-key API retry may publish the same event again. Concurrent reconciliations and already queued duplicates are safe because processing is fenced. Reconciliation repairs DB-before-publish gaps; it does not make MongoDB and RabbitMQ atomic. API key retries also recover the same job rather than creating another.

Lifecycle: `pending -> processing -> completed | failed`. A worker atomically claims a job using a 60-second renewable lease and unique fencing token. Renew every 20 seconds, retrying transient database errors after two seconds; the function call deadline is 20 seconds. Concurrent duplicate deliveries do not execute the same active job: defer them unacknowledged until a durable terminal result or a valid new claim. Terminal jobs do not repeat business processing. The exhausted DLQ exception above still applies. An expired `processing` lease can be reset to `pending` by compare-and-set reconciliation, invalidating the old token. Preserve the original snapshot and retry the same job. All progress/completion updates require the current fencing token.

Before invoking the function, persist one immutable snapshot and its hash in MongoDB. Lease recovery must reuse that snapshot. The function only writes deterministic bytes from this snapshot to `reports/{job_id}.csv`, so an old in-flight invocation cannot overwrite a newer different snapshot. A completion update occurs only after validating the function response, expected key, snapshot hash, checksum and object availability, with majority durability. A crash after object creation but before status save is retried safely. An object may temporarily exist while the job is processing; downloads remain gated by completed state. No cross-store transaction is claimed.

## Local event-driven function interface

The worker invokes `POST /invoke` on the private `report-generator` service, `Content-Type: application/json`, using FunctionInvocation below (maximum 1 MiB). This is an explicit local training emulation: stateless invocation handler, event input, no analytics database reads or local durable state. It is not a production FaaS platform and has no proven autoscaling or cold-start behavior.

The function validates the event/hash, generates UTF-8 CSV and saves it to the configured private `REPORT_BUCKET` (proposed `linqo-reports`) in MinIO. The request cannot choose a bucket or object key. The key is always `reports/{job_id}.csv`. Repeated valid calls with the same immutable snapshot produce identical bytes and the same key. MinIO credentials come from environment/secrets and never appear in responses.

CSV serialization is versioned by contract 1.0: header `job_id,code,snapshot_at,date,clicks,total_clicks`, LF line endings including the final newline, no BOM, standard comma/double-quote escaping, one row per ascending UTC date. With zero clicks emit one row with an empty date and zero clicks/total. All values are generated validated IDs, timestamps or integers; no user destination strings enter CSV. Byte size and SHA-256 are calculated from the saved bytes. The success example below corresponds to these rules.

HTTP 200 uses FunctionSuccess only after successful object storage. HTTP 422 uses FunctionFailure with INVALID_EVENT and retryable=false; HTTP 503 uses OBJECT_STORE_UNAVAILABLE and retryable=true; HTTP 500 uses INTERNAL_ERROR with retryable=true. A syntactically malformed/unparseable request may not contain a valid job_id: then return a generic sanitized transport error without a fabricated job ID; the worker treats the non-200 response as a failed invocation. A timeout has an unknown write outcome and is safe to retry with the same frozen input. The worker validates every response; the function does not mark the MongoDB job completed itself.

Function `/healthz` tests only process liveness; `/readyz` checks MinIO/bucket availability with a bounded real probe. Monitoring-specific schemas are owned by Student C and require a separate contract review before implementation; this document does not authorize implementing that service.

## Version compatibility and change control

Current producers and consumers accept exactly schema_version `1.0` and the fields below. Unsupported versions go to quarantine. Changes, including optional fields, require a reviewed contract PR before rollout. Additive minor versions require explicitly updated compatible consumers first. Breaking changes use a new major exchange/queue namespace and a documented drain/migration; do not silently reinterpret v1 messages.

The schemas and examples below are proposed contracts, not test execution or integration evidence. Contract validation is documented in [foundation validation](../docs/foundation_validation.md).

### Schema: ClickEvent

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_version",
    "event_type",
    "event_id",
    "occurred_at",
    "correlation_id",
    "payload"
  ],
  "properties": {
    "schema_version": {
      "type": "string",
      "const": "1.0"
    },
    "event_type": {
      "type": "string",
      "const": "click.recorded"
    },
    "event_id": {
      "type": "string",
      "format": "uuid",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
    },
    "occurred_at": {
      "type": "string",
      "format": "date-time",
      "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d{1,6})?Z$"
    },
    "correlation_id": {
      "type": "string",
      "format": "uuid",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
    },
    "payload": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "code",
        "clicked_at"
      ],
      "properties": {
        "code": {
          "type": "string",
          "pattern": "^[A-Za-z0-9]{8}$",
          "minLength": 8,
          "maxLength": 8
        },
        "clicked_at": {
          "type": "string",
          "format": "date-time",
          "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d{1,6})?Z$"
        }
      }
    }
  }
}
```

### Example: ClickEvent

```json
{
  "schema_version": "1.0",
  "event_type": "click.recorded",
  "event_id": "3ef857a6-5e21-4ad8-96fe-9d91940e4f36",
  "occurred_at": "2026-12-10T12:00:00Z",
  "correlation_id": "7651a866-c10b-41c3-9695-24847c08aa5a",
  "payload": {
    "code": "Ab3dE9xZ",
    "clicked_at": "2026-12-10T12:00:00Z"
  }
}
```

### Schema: ReportRequested

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_version",
    "event_type",
    "event_id",
    "occurred_at",
    "correlation_id",
    "payload"
  ],
  "properties": {
    "schema_version": {
      "type": "string",
      "const": "1.0"
    },
    "event_type": {
      "type": "string",
      "const": "report.requested"
    },
    "event_id": {
      "type": "string",
      "format": "uuid",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
    },
    "occurred_at": {
      "type": "string",
      "format": "date-time",
      "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d{1,6})?Z$"
    },
    "correlation_id": {
      "type": "string",
      "format": "uuid",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
    },
    "payload": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "job_id",
        "code",
        "format",
        "requested_at"
      ],
      "properties": {
        "job_id": {
          "type": "string",
          "format": "uuid",
          "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
        },
        "code": {
          "type": "string",
          "pattern": "^[A-Za-z0-9]{8}$",
          "minLength": 8,
          "maxLength": 8
        },
        "format": {
          "type": "string",
          "const": "csv"
        },
        "requested_at": {
          "type": "string",
          "format": "date-time",
          "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d{1,6})?Z$"
        }
      }
    }
  }
}
```

### Example: ReportRequested

```json
{
  "schema_version": "1.0",
  "event_type": "report.requested",
  "event_id": "8f17dbf1-3290-4dea-8a11-c93e8c62fc41",
  "occurred_at": "2026-12-10T12:00:00Z",
  "correlation_id": "7651a866-c10b-41c3-9695-24847c08aa5a",
  "payload": {
    "job_id": "8f17dbf1-3290-4dea-8a11-c93e8c62fc41",
    "code": "Ab3dE9xZ",
    "format": "csv",
    "requested_at": "2026-12-10T12:00:00Z"
  }
}
```

### Schema: FunctionInvocation

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_version",
    "event_type",
    "event_id",
    "occurred_at",
    "correlation_id",
    "payload"
  ],
  "properties": {
    "schema_version": {
      "type": "string",
      "const": "1.0"
    },
    "event_type": {
      "type": "string",
      "const": "report.generate"
    },
    "event_id": {
      "type": "string",
      "format": "uuid",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
    },
    "occurred_at": {
      "type": "string",
      "format": "date-time",
      "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d{1,6})?Z$"
    },
    "correlation_id": {
      "type": "string",
      "format": "uuid",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
    },
    "payload": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "job_id",
        "format",
        "snapshot",
        "snapshot_hash"
      ],
      "properties": {
        "job_id": {
          "type": "string",
          "format": "uuid",
          "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
        },
        "format": {
          "type": "string",
          "const": "csv"
        },
        "snapshot": {
          "type": "object",
          "additionalProperties": false,
          "required": [
            "code",
            "snapshot_at",
            "total_clicks",
            "daily_clicks"
          ],
          "properties": {
            "code": {
              "type": "string",
              "pattern": "^[A-Za-z0-9]{8}$",
              "minLength": 8,
              "maxLength": 8
            },
            "snapshot_at": {
              "type": "string",
              "format": "date-time",
              "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d{1,6})?Z$"
            },
            "total_clicks": {
              "type": "integer",
              "format": "int64",
              "minimum": 0
            },
            "daily_clicks": {
              "type": "array",
              "maxItems": 10000,
              "items": {
                "type": "object",
                "additionalProperties": false,
                "required": [
                  "date",
                  "clicks"
                ],
                "properties": {
                  "date": {
                    "type": "string",
                    "format": "date"
                  },
                  "clicks": {
                    "type": "integer",
                    "format": "int64",
                    "minimum": 0
                  }
                }
              }
            }
          }
        },
        "snapshot_hash": {
          "type": "string",
          "pattern": "^[0-9a-f]{64}$"
        }
      }
    }
  }
}
```

### Example: FunctionInvocation

```json
{
  "schema_version": "1.0",
  "event_type": "report.generate",
  "event_id": "8f17dbf1-3290-4dea-8a11-c93e8c62fc41",
  "occurred_at": "2026-12-10T12:00:00Z",
  "correlation_id": "7651a866-c10b-41c3-9695-24847c08aa5a",
  "payload": {
    "job_id": "8f17dbf1-3290-4dea-8a11-c93e8c62fc41",
    "format": "csv",
    "snapshot": {
      "code": "Ab3dE9xZ",
      "snapshot_at": "2026-12-10T12:00:00Z",
      "total_clicks": 2,
      "daily_clicks": [
        {
          "date": "2026-12-10",
          "clicks": 2
        }
      ]
    },
    "snapshot_hash": "04302d4b556f176bc04039c4b39f38feaf49a2cae8ff1e228137bf55c81f7e11"
  }
}
```

### Schema: FunctionSuccess

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_version",
    "job_id",
    "status",
    "object_key",
    "content_type",
    "size_bytes",
    "sha256",
    "snapshot_hash"
  ],
  "properties": {
    "schema_version": {
      "type": "string",
      "const": "1.0"
    },
    "job_id": {
      "type": "string",
      "format": "uuid",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
    },
    "status": {
      "type": "string",
      "const": "completed"
    },
    "object_key": {
      "type": "string",
      "pattern": "^reports/[0-9a-f-]{36}\\.csv$"
    },
    "content_type": {
      "type": "string",
      "const": "text/csv"
    },
    "size_bytes": {
      "type": "integer",
      "minimum": 1
    },
    "sha256": {
      "type": "string",
      "pattern": "^[0-9a-f]{64}$"
    },
    "snapshot_hash": {
      "type": "string",
      "pattern": "^[0-9a-f]{64}$"
    }
  }
}
```

### Example: FunctionSuccess

```json
{
  "schema_version": "1.0",
  "job_id": "8f17dbf1-3290-4dea-8a11-c93e8c62fc41",
  "status": "completed",
  "object_key": "reports/8f17dbf1-3290-4dea-8a11-c93e8c62fc41.csv",
  "content_type": "text/csv",
  "size_bytes": 131,
  "sha256": "26f34e53e870493071d6caac520b791879c6ca1bbce099824610d2885c650fb8",
  "snapshot_hash": "04302d4b556f176bc04039c4b39f38feaf49a2cae8ff1e228137bf55c81f7e11"
}
```

### Schema: FunctionFailure

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_version",
    "job_id",
    "status",
    "error"
  ],
  "properties": {
    "schema_version": {
      "type": "string",
      "const": "1.0"
    },
    "job_id": {
      "type": "string",
      "format": "uuid",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
    },
    "status": {
      "type": "string",
      "const": "failed"
    },
    "error": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "code",
        "message",
        "retryable"
      ],
      "properties": {
        "code": {
          "type": "string",
          "enum": [
            "INVALID_EVENT",
            "OBJECT_STORE_UNAVAILABLE",
            "INTERNAL_ERROR"
          ]
        },
        "message": {
          "type": "string",
          "minLength": 1,
          "maxLength": 256
        },
        "retryable": {
          "type": "boolean"
        }
      }
    }
  }
}
```

### Example: FunctionFailure

```json
{
  "schema_version": "1.0",
  "job_id": "8f17dbf1-3290-4dea-8a11-c93e8c62fc41",
  "status": "failed",
  "error": {
    "code": "OBJECT_STORE_UNAVAILABLE",
    "message": "Object storage is unavailable.",
    "retryable": true
  }
}
```

## References

- [RabbitMQ publisher confirmations and consumer acknowledgments](https://www.rabbitmq.com/docs/confirms): separate reliability responsibilities.
- [RabbitMQ dead-lettering](https://www.rabbitmq.com/docs/dlx): automatic forwarding limitations motivate explicit confirmed quarantine transfer.
- [MongoDB transactions](https://www.mongodb.com/docs/manual/core/transactions/): atomic deduplication plus counter updates in a replica set.
