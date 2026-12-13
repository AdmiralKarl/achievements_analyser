#!/bin/sh
# Usage: backup.sh <folder>. Dumps the database into <folder>.
set -eu

if [ "$#" -ne 1 ]; then
    echo "usage: $0 <folder>" >&2
    exit 2
fi

# The dump holds the password hashes of the web users
umask 077
mkdir -p "$1"
folder=$(cd "$1" && pwd)
file="$folder/achievements-$(date -u +%Y-%m-%dT%H%M%SZ).dump"

# Compose needs the folder of compose.yaml and .env
cd "$(dirname "$0")"
# A failed dump leaves no file that looks like a backup
trap 'rm -f "$file.part"' EXIT
docker compose exec -T postgres pg_dump -U postgres -Fc achievements > "$file.part"
mv "$file.part" "$file"
echo "$file"
