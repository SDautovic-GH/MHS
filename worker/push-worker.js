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

function concatBytes(...arrays) {
  const total = arrays.reduce((sum, a) => sum + a.byteLength, 0);
  const out = new Uint8Array(total);
  let offset = 0;
  for (const a of arrays) {
    out.set(a instanceof Uint8Array ? a : new Uint8Array(a), offset);
    offset += a.byteLength;
  }
  return out;
}

async function hkdfDerive(ikm, salt, info, lengthBits) {
  const key = await crypto.subtle.importKey('raw', ikm, 'HKDF', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits(
    { name: 'HKDF', hash: 'SHA-256', salt, info },
    key,
    lengthBits
  );
  return new Uint8Array(bits);
}

// RFC 8291 (aes128gcm) Web Push payload encryption using pure Web Crypto.
async function encryptPushPayload(subscription, payloadObj) {
  const encoder = new TextEncoder();
  const uaPublicBytes = base64UrlDecode(subscription.keys.p256dh);
  const authSecret = base64UrlDecode(subscription.keys.auth);
  if (uaPublicBytes.length !== 65 || uaPublicBytes[0] !== 0x04) {
    throw new Error('Invalid subscription p256dh key');
  }

  const asKeyPair = await crypto.subtle.generateKey(
    { name: 'ECDH', namedCurve: 'P-256' },
    true,
    ['deriveBits']
  );
  const asPublicBytes = new Uint8Array(await crypto.subtle.exportKey('raw', asKeyPair.publicKey));
  const uaPublicKey = await crypto.subtle.importKey(
    'raw',
    uaPublicBytes,
    { name: 'ECDH', namedCurve: 'P-256' },
    false,
    []
  );

  const ecdhSecret = new Uint8Array(await crypto.subtle.deriveBits(
    { name: 'ECDH', public: uaPublicKey },
    asKeyPair.privateKey,
    256
  ));

  const keyInfo = concatBytes(encoder.encode('WebPush: info\0'), uaPublicBytes, asPublicBytes);
  const ikm = await hkdfDerive(ecdhSecret, authSecret, keyInfo, 256);

  const salt = crypto.getRandomValues(new Uint8Array(16));
  const cek = await hkdfDerive(ikm, salt, encoder.encode('Content-Encoding: aes128gcm\0'), 128);
  const nonce = await hkdfDerive(ikm, salt, encoder.encode('Content-Encoding: nonce\0'), 96);

  // RFC 8188 single final record: plaintext followed by delimiter byte 0x02.
  const plaintext = encoder.encode(JSON.stringify(payloadObj));
  const padded = concatBytes(plaintext, new Uint8Array([0x02]));

  const aesKey = await crypto.subtle.importKey('raw', cek, { name: 'AES-GCM' }, false, ['encrypt']);
  const ciphertext = new Uint8Array(await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv: nonce },
    aesKey,
    padded
  ));

  const header = new Uint8Array(16 + 4 + 1 + asPublicBytes.byteLength);
  header.set(salt, 0);
  new DataView(header.buffer).setUint32(16, 4096, false);
  header[20] = asPublicBytes.byteLength;
  header.set(asPublicBytes, 21);

  return concatBytes(header, ciphertext);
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

async function sendPushNotification(subscription, payload, env) {
  const hasKeys = subscription && subscription.keys && subscription.keys.p256dh && subscription.keys.auth;
  const hasContent = payload && (payload.title || payload.body || payload.url);
  if (!hasKeys || !hasContent) {
    return sendEmptyTickle(subscription, env);
  }

  const endpointUrl = new URL(subscription.endpoint);
  const audience = `${endpointUrl.protocol}//${endpointUrl.host}`;
  const jwt = await createVapidJwt(
    audience,
    env.VAPID_SUBJECT || 'mailto:admin@mhs.dautovic.com',
    env.VAPID_PUBLIC_KEY,
    env.VAPID_PRIVATE_KEY
  );
  const body = await encryptPushPayload(subscription, {
    title: payload.title || 'MHS Sports',
    body: payload.body || 'New scores or schedule updates are live.',
    url: payload.url || './',
    tag: payload.tag || (payload.sport ? `mhs-${payload.sport}` : 'mhs-sports-update')
  });

  return fetch(subscription.endpoint, {
    method: 'POST',
    headers: {
      'TTL': '86400',
      'Authorization': `vapid t=${jwt}, k=${env.VAPID_PUBLIC_KEY}`,
      'Content-Encoding': 'aes128gcm',
      'Content-Type': 'application/octet-stream',
      'Content-Length': String(body.byteLength)
    },
    body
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

      let sent = 0;
      let pruned = 0;
      let failed = 0;
      let cursor;

      do {
        const listed = await env.SUBSCRIPTIONS.list({ prefix: 'sub:', cursor });
        for (const entry of listed.keys) {
          const raw = await env.SUBSCRIPTIONS.get(entry.name);
          if (!raw) continue;
          const record = JSON.parse(raw);
          if (!matchesSports(record.sports, payload.sport)) continue;

          try {
            const res = await sendPushNotification(record.subscription, payload, env);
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
        cursor = listed.list_complete ? undefined : listed.cursor;
      } while (cursor);

      return jsonResponse({ ok: true, sent, pruned, failed }, 200, cors);
    }

    return jsonResponse({ error: 'Not found' }, 404, cors);
  }
};
