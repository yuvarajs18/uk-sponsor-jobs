#!/usr/bin/env bash
# Copy the Supabase project's keys into GitHub Actions secrets and Vercel environment variables.
# The keys go straight from one command to the next: they're never printed or saved in a file.
#   bash scripts/set_secrets.sh
set -euo pipefail
REF="${SUPABASE_REF:-ohjaakaofdyqqfeyzerg}"
URL="https://$REF.supabase.co"
cd "$(dirname "$0")/.."

keys=$(npx --yes supabase@latest projects api-keys --project-ref "$REF" --reveal -o json 2>/dev/null \
    || npx --yes supabase@latest projects api-keys --project-ref "$REF" -o json)
pick() {  # pick public|secret
  printf '%s' "$keys" | python3 -c '
import json, sys
want = sys.argv[1]
data = json.load(sys.stdin)
rows = data if isinstance(data, list) else data.get("keys") or data.get("api_keys") or []
names = {"public": ("anon", "publishable"), "secret": ("service_role", "secret")}[want]
for n in names:
    for k in rows:
        if n in (str(k.get("name", "")).lower(), str(k.get("type", "")).lower()) and k.get("api_key") and "*" not in k["api_key"]:
            print(k["api_key"]); sys.exit(0)
sys.exit("Could not find the %s key. Copy it from Supabase > Project Settings > API Keys instead." % want)
' "$1"
}
ANON=$(pick public)
SERVICE=$(pick secret)

echo "GitHub Actions secrets (for the 6-hourly job update):"
printf '%s' "$URL" | gh secret set SUPABASE_URL && echo "  SUPABASE_URL set"
printf '%s' "$SERVICE" | gh secret set SUPABASE_SERVICE_ROLE_KEY && echo "  SUPABASE_SERVICE_ROLE_KEY set"

echo "Vercel environment variables (for the website):"
for pair in "SUPABASE_URL:$URL" "SUPABASE_ANON_KEY:$ANON" "SUPABASE_SERVICE_ROLE_KEY:$SERVICE"; do
  name=${pair%%:*}; value=${pair#*:}
  npx --yes vercel@latest env rm "$name" production --yes >/dev/null 2>&1 || true
  printf '%s' "$value" | npx --yes vercel@latest env add "$name" production >/dev/null && echo "  $name set"
done
echo "Done. Nothing secret was printed."
