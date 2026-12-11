#!/bin/bash
set -euo pipefail
umask 077
printf '%s' "$MONGO_REPLICA_KEY" > /tmp/linqo.key
chown mongodb:mongodb /tmp/linqo.key
chmod 400 /tmp/linqo.key
exec /usr/local/bin/docker-entrypoint.sh mongod --bind_ip_all --replSet linqo-rs --keyFile /tmp/linqo.key --wiredTigerCacheSizeGB 0.25
