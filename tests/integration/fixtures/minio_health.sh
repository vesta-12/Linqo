#!/bin/bash
# The pinned minimal image has bash but no curl; query the actual readiness endpoint.
set -euo pipefail
exec 3<>/dev/tcp/127.0.0.1/9000
printf 'GET /minio/health/ready HTTP/1.0\r\nHost: localhost\r\n\r\n' >&3
IFS= read -r -t 1 status <&3
[[ "$status" == *" 200 "* ]]
