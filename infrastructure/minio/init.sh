#!/bin/bash
set -euo pipefail
umask 077
export MC_CONFIG_DIR=/tmp/linqo-mc
[[ "$REPORT_BUCKET" =~ ^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$ ]] || exit 1
mc_cmd() { timeout 60 mc "$@" >/dev/null 2>&1; }
for i in $(seq 1 20); do
  if mc_cmd alias set local http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" && mc_cmd ready local; then break; fi
  if [ "$i" = 20 ]; then echo 'MinIO unavailable' >&2; exit 1; fi
  sleep 2
done
mc_cmd mb --ignore-existing "local/$REPORT_BUCKET"
mc_cmd anonymous set none "local/$REPORT_BUCKET"
for mode in reader writer; do
  if [ "$mode" = reader ]; then user=$S3_ACCESS_KEY_ID; secret=$S3_SECRET_ACCESS_KEY; actions='"s3:GetObject"'; else user=$S3_WRITER_ACCESS_KEY; secret=$S3_WRITER_SECRET_KEY; actions='"s3:GetObject","s3:PutObject"'; fi
  printf '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":["s3:GetBucketLocation","s3:ListBucket"],"Resource":["arn:aws:s3:::%s"]},{"Effect":"Allow","Action":[%s],"Resource":["arn:aws:s3:::%s/reports/*"]}]}' "$REPORT_BUCKET" "$actions" "$REPORT_BUCKET" > "/tmp/linqo-$mode.json"
  mc_cmd admin policy create local "linqo-$mode" "/tmp/linqo-$mode.json"
  if ! mc_cmd admin user info local "$user"; then mc_cmd admin user add local "$user" "$secret"; fi
  mc_cmd admin policy attach local "linqo-$mode" --user "$user"
  mc_cmd alias set "$mode" http://minio:9000 "$user" "$secret"
  mc_cmd ls "$mode/$REPORT_BUCKET"
done
echo 'Private report bucket and scoped users ready'
