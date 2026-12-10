#!/bin/bash
# Test-only single-member replica set: snapshot reads, not the final three-node deployment.
set -euo pipefail
umask 077
printf '%s' "$TEST_MONGO_REPLICA_KEY" > /tmp/linqo-test.key
chown mongodb:mongodb /tmp/linqo-test.key
chmod 400 /tmp/linqo-test.key
exec /usr/local/bin/docker-entrypoint.sh mongod --bind_ip_all --wiredTigerCacheSizeGB 0.25 \
    --replSet linqo-test --keyFile /tmp/linqo-test.key
