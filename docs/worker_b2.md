# B-2 click worker implementation

AI-assisted draft for Student B review. Base: 630c588. This overlay adds an independent click consumer; report jobs are not consumed until B-3. No public API or broker topology changes.

The worker validates immutable event and AMQP properties; a snapshot/majority MongoDB transaction inserts the deduplication marker and updates both total and UTC-day counts. Duplicate key errors are checked against a majority-visible marker, not assumed to be duplicates. Unknown links are rejected. Three bounded attempts per delivery with 1/2 second delays; terminal errors are transferred to the existing dead exchange with mandatory routing and positive confirm before ACK. If the transfer fails, the connection closes and the unacked delivery is eligible for redelivery after backoff. At-least-once delivery, not exactly-once transport. Sync Mongo operations run off the AMQP event loop. One active delivery per worker in this initial version; prefetch is 10. The worker shares the existing hash-pinned dependency lock but has its own image and entrypoint.

Use an isolated Compose project. With existing B-1 services healthy:

```sh
bash scripts/worker_compose.sh -p linqo-b1 run --rm --no-deps --build worker-check
bash scripts/worker_compose.sh -p linqo-b1 up -d rabbitmq-topology api-indexes
bash scripts/worker_compose.sh -p linqo-b1 up -d worker api-1 api-2 nginx
```

The integration check covers sequential/concurrent duplicates, conflicting IDs, unknown links and UTC boundaries. Real redirect/queue/DLQ tests, DB outage recovery, shutdown and unknown commit outcome experiments remain pending; do not claim B-2 acceptance until verified. Test link creation is synthetic and not an end-to-end demonstration. Storage persistence and full API regression also remain pending.
