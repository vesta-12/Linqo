# Student B — Phase B-1 storage candidate

AI-assisted implementation against Student A base d3808fd. Runtime evidence is pending; do not report this as accepted. No existing files are modified. The storage overlay connects to the existing private network and API indexes job. Three voting MongoDB members use separate volumes, keyfile authentication, majority writes and a simple-collation unique daily index. The API and worker use separate database-level readWrite users; narrower collection-level roles remain a hardening item. Root credentials are restricted to bootstrap/diagnostics. MinIO uses separate bucket-scoped API reader and writer accounts, no public port, and an idempotent initializer.

## Local startup

Run from the repository root on the Student B branch:

```sh
python scripts/init_local_env.py # only if .env does not exist
python scripts/init_storage_env.py
bash scripts/storage_compose.sh config --quiet
bash scripts/storage_compose.sh -p linqo-b1 up -d --build mongo-init minio-init
bash scripts/storage_compose.sh -p linqo-b1 ps -a
bash scripts/storage_compose.sh -p linqo-b1 logs mongo-init minio-init
bash scripts/storage_compose.sh -p linqo-b1 run --rm --build storage-check
```

Run the smoke check again after restarting mongo1/2/3 and minio and waiting for election. For API integration, start nginx via the same project (`bash scripts/storage_compose.sh -p linqo-b1 up -d --build nginx`); this also starts existing RabbitMQ, API instances and index migration. Existing host ports may conflict with another project. Do not delete other projects' volumes. To stop this isolated project use `bash scripts/storage_compose.sh -p linqo-b1 down` (no `-v`).

## Limitations / decisions to verify

The MongoDB image and community MinIO digest are taken from A's known test overlay, not independently certified. MinIO is an old third-party community build; verify manifest/architecture, mc/curl availability, provenance and security before accepting it as production-intended. A newer reviewed digest can be selected via LINQO_MINIO_IMAGE. Replica bootstrap and account provisioning require actual Docker validation. The smoke test proves storage behavior only; API download, persistence across restart, failover experiment, transactional click processing and real end-to-end reports still require later testing. MongoDB role and index choices should be agreed with A. Do not change root credentials on existing volumes without an explicit rotation procedure. No AWS resources required.
