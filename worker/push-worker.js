/**
 * MHS Sports Web Push Worker (Cloudflare Workers + KV)
 * Zero-dependency Web Push subscription store and VAPID notification sender.
 *
 * Required KV binding: SUBSCRIPTIONS
 * Required secrets: VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT, PUSH_ADMIN_TOKEN
 */

const DEFAULT_ORIGIN = 'https://mhs.dautovic.com';

function corsHeaders(request, env) {
  const origin = request.headers.get('Origin') || '';
  const allowed = env.ALLOWED_ORIGIN || DEFAULT_ORIGIN;
  const isLocal = origin.startsWith('http://localhost:') || origin.startsWith('http://127.0.0.1:');
  const allowOrigin = (origin === allowed || isLocal) ? origin : allowed;
  return {
    'Access-Control-Allow-Origin': allowOrigin,
    'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, Authorization',
    'Vary': 'Origin'
  };
}

function jsonResponse(body, status, headers) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers }
  });
}

async function endpointKey(endpoint) {
  const data = new TextEncoder().encode(endpoint);
  const digest = await crypto.subtle.digest('SHA-256', data);
  const bytes = new Uint8Array(digest);
  return 'sub:' + Array.from(bytes).map((b) => b.toString(16).padStart(2, '0')).join('');
}

function base64UrlEncode(buffer) {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
  let binary = '';
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '');
}

function base64UrlDecode(str) {
  const padding = '='.repeat((4 - str.length % 4) % 4);
  const base64 = (str + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(base64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

async function createVapidJwt(audience, subject, publicKeyB64, privateKeyB64) {
  const header = base64UrlEncode(new TextEncoder().encode(JSON.stringify({ typ: 'JWT', alg: 'ES256' })));
  const exp = Math.floor(Date.now() / 1000) + 12 * 3600;
  const payload = base64UrlEncode(new TextEncoder().encode(JSON.stringify({ aud: audience, exp, sub: subject })));
  const signingInput = `${header}.${payload}`;

  const pubBytes = base64UrlDecode(publicKeyB64);
  if (pubBytes.length !== 65 || pubBytes[0] !== 0x04) {
    throw new Error('VAPID_PUBLIC_KEY must be an uncompressed P-256 public key');
  }
  const jwk = {
    kty: 'EC',
    crv: 'P-256',
    x: base64UrlEncode(pubBytes.slice(1, 33)),
    y: base64UrlEncode(pubBytes.slice(33, 65)),
    d: privateKeyB64,
    ext: true
  };
  const key = await crypto.subtle.importKey(
    'jwk',
    jwk,
    { name: 'ECDSA', namedCurve: 'P-256' },
    false,
    ['sign']
  );
  const sig = await crypto.subtle.sign(
    { name: 'ECDSA', hash: 'SHA-256' },
    key,
    new TextEncoder().encode(signingInput)
  );
  return `${signingInput}.${base64UrlEncode(sig)}`;
}

async function sendEmptyTickle(subscription, env) {
  const endpointUrl = new URL(subscription.endpoint);
  const audience = `${endpointUrl.protocol}//${endpointUrl.host}`;
  const jwt = await createVapidJwt(
    audience,
    env.VAPID_SUBJECT || 'mailto:admin@mhs.dautovic.com',
    env.VAPID_PUBLIC_KEY,
    env.VAPID_PRIVATE_KEY
  );
  return fetch(subscription.endpoint, {
    method: 'POST',
    headers: {
      'TTL': '86400',
      'Authorization': `vapid t=${jwt}, k=${env.VAPID_PUBLIC_KEY}`,
      'Content-Length': '0'
    }
  });
}

function matchesSports(subSports, messageSport) {
  if (!messageSport || messageSport === 'all') return true;
  if (!Array.isArray(subSports) || subSports.length === 0) return true;
  return subSports.includes(messageSport);
}

export default {
  async fetch(request, env) {
    const cors = corsHeaders(request, env);
    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: cors });
    }

    const url = new URL(request.url);

    if (request.method === 'GET' && url.pathname === '/health') {
      return jsonResponse({ ok: true, configured: Boolean(env.VAPID_PUBLIC_KEY && env.SUBSCRIPTIONS) }, 200, cors);
    }

    if (request.method === 'GET' && url.pathname === '/vapid-public-key') {
      if (!env.VAPID_PUBLIC_KEY) {
        return jsonResponse({ error: 'VAPID_PUBLIC_KEY not configured' }, 503, cors);
      }
      return jsonResponse({ vapidPublicKey: env.VAPID_PUBLIC_KEY }, 200, cors);
    }

    if (request.method === 'POST' && url.pathname === '/subscribe') {
      let body;
      try {
        body = await request.json();
      } catch {
        return jsonResponse({ error: 'Invalid JSON body' }, 400, cors);
      }
      const sub = body && body.subscription;
      if (!sub || !sub.endpoint) {
        return jsonResponse({ error: 'Missing subscription.endpoint' }, 400, cors);
      }
      const key = await endpointKey(sub.endpoint);
      const record = {
        subscription: sub,
        sports: Array.isArray(body.sports) ? body.sports : [],
        updatedAt: new Date().toISOString()
      };
      await env.SUBSCRIPTIONS.put(key, JSON.stringify(record));
      return jsonResponse({ ok: true }, 200, cors);
    }

    if (request.method === 'DELETE' && url.pathname === '/subscribe') {
      let body;
      try {
        body = await request.json();
      } catch {
        return jsonResponse({ error: 'Invalid JSON body' }, 400, cors);
      }
      if (!body || !body.endpoint) {
        return jsonResponse({ error: 'Missing endpoint' }, 400, cors);
      }
      const key = await endpointKey(body.endpoint);
      await env.SUBSCRIPTIONS.delete(key);
      return jsonResponse({ ok: true }, 200, cors);
    }

    if (request.method === 'POST' && url.pathname === '/send') {
      const auth = request.headers.get('Authorization') || '';
      if (!env.PUSH_ADMIN_TOKEN || auth !== `Bearer ${env.PUSH_ADMIN_TOKEN}`) {
        return jsonResponse({ error: 'Unauthorized' }, 401, cors);
      }
      if (!env.VAPID_PUBLIC_KEY || !env.VAPID_PRIVATE_KEY) {
        return jsonResponse({ error: 'VAPID keys not configured' }, 503, cors);
      }

      let payload = {};
      try {
        payload = await request.json();
      } catch {
        return jsonResponse({ error: 'Invalid JSON body' }, 400, cors);
      }

      const listed = await env.SUBSCRIPTIONS.list({ prefix: 'sub:' });
      let sent = 0;
      let pruned = 0;
      let failed = 0;

      for (const entry of listed.keys) {
        const raw = await env.SUBSCRIPTIONS.get(entry.name);
        if (!raw) continue;
        const record = JSON.parse(raw);
        if (!matchesSports(record.sports, payload.sport)) continue;

        try {
          const res = await sendEmptyTickle(record.subscription, env);
          if (res.status === 404 || res.status === 410) {
            await env.SUBSCRIPTIONS.delete(entry.name);
            pruned++;
          } else if (res.ok) {
            sent++;
          } else {
            failed++;
          }
        } catch {
          failed++;
        }
      }

      return jsonResponse({ ok: true, sent, pruned, failed }, 200, cors);
    }

    return jsonResponse({ error: 'Not found' }, 404, cors);
  }
};
