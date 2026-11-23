#!/bin/bash
set -e
umask 077

temp_fil=$(mktemp "$HOME/backup_oevelse.XXXXXX")
trap 'rm -f -- "$temp_fil"' EXIT

pg_dump -w -Fc -d backup_oevelse > "$temp_fil"
mv -- "$temp_fil" "$HOME/projekt-test/backup_oevelse_automatisk.dump"

"$HOME/scripts/backup-test.sh"
