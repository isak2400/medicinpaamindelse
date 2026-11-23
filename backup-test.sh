#!/bin/bash
umask 077

mkdir -p "$HOME/backup-logs"
exec >> "$HOME/backup-logs/backup-test.log" 2>&1

echo "START: $(date -Is)"

if [ ! -d "$HOME/projekt-test" ]; then
	echo "FEJL: Kildemappen mangler"
	exit 1
fi

rsync -av --chmod=D700,F600 \
	-e "ssh -o IdentityAgent=none -i /home/ubuntu1/.ssh/id_ed25519_backup_cron -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=10" \
	"$HOME/projekt-test/" \
	server1@192.168.40.10:./

backup_status=$?

echo "SLUT: $(date -Is) Status: $backup_status"
exit "$backup_status"
