# MHS Sports Web Push Worker

| Field | Value |
| :--- | :--- |
| **Runtime** | Cloudflare Workers (zero npm dependencies) |
| **Storage** | Cloudflare KV binding `SUBSCRIPTIONS` |
| **Entry Point** | `push-worker.js` |
| **Config Template** | `wrangler.toml` |
| **CI Trigger Helper** | `../send_push.py` |

---

## Endpoints

| Method | Path | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Returns `{ ok, configured }` |
| `GET` | `/vapid-public-key` | Public | Returns `{ vapidPublicKey }` |
| `POST` | `/subscribe` | Public | Saves `{ subscription, sports }` to KV |
| `DELETE` | `/subscribe` | Public | Deletes subscription by `endpoint` |
| `POST` | `/send` | `Bearer <PUSH_ADMIN_TOKEN>` | Sends VAPID tickle push to matching subscribers and prunes `404`/`410` endpoints |

---

## Deployment Checklist

1. Create the KV namespace and copy the returned ID into `wrangler.toml`:
   ```bash
   npx wrangler kv namespace create SUBSCRIPTIONS
   ```
2. Generate VAPID keys (uncompressed base64url P-256 public key + base64url private scalar):
   ```bash
   npx web-push generate-vapid-keys --json
   ```
3. Set Worker secrets:
   ```bash
   npx wrangler secret put VAPID_PUBLIC_KEY
   npx wrangler secret put VAPID_PRIVATE_KEY
   npx wrangler secret put VAPID_SUBJECT
   npx wrangler secret put PUSH_ADMIN_TOKEN
   ```
4. Deploy the Worker:
   ```bash
   npx wrangler deploy
   ```
5. Paste the public key and `https://<your-worker>.workers.dev/subscribe` into `PUSH_CONFIG` in `../index.html`.
6. (Optional) Add `PUSH_WORKER_URL` and `PUSH_ADMIN_TOKEN` as GitHub Actions repository secrets to call `python send_push.py` after score updates.
