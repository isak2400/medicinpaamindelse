#!/bin/bash
set -euo pipefail
umask 077

backup_dir="$HOME/db-backups"
mkdir -p "$backup_dir"

temp_file=$(mktemp "$backup_dir/medicinpaamindelse_$(date +%F_%H%M%S)_XXXXXX.dump.part")
trap 'rm -f -- "$temp_file"' EXIT
backup_file="${temp_file%.part}"

pg_dump -w -h localhost -U medicin_app -Fc -f "$temp_file" medicinpaamindelse
mv -- "$temp_file" "$backup_file"

rsync -pv -e "ssh -i $HOME/.ssh/id_ed25519_backup_pi -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes" \
  "$backup_file" server1@192.168.40.10:./
printf 'Backup overført: %s\n' "$(basename "$backup_file")"
