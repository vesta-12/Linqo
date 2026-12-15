#!/bin/bash
set -euo pipefail
# Each attempt has its own timeout; never reconfigure an existing set.
for i in $(seq 1 30); do
  if timeout 60 mongosh --quiet --nodb --file /storage/init.js; then exit 0; fi
  sleep 3
done
printf '%s\n' 'Replica initialization did not finish within the bounded startup window' >&2
exit 1
