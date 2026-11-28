// Vercel serverless function: stores the tracker's goal.json data in a private Redis key (Upstash).
// Needs three environment variables on the Vercel project:
//   TRACKER_KEY                      your own long secret; the page asks for it once per browser
//   KV_REST_API_URL + KV_REST_API_TOKEN      (or UPSTASH_REDIS_REST_URL + UPSTASH_REDIS_REST_TOKEN)
//                                    added automatically when you connect an Upstash Redis database
const crypto = require('crypto');

const DATA_KEY = 'director-tracker:goal';
const MAX_BYTES = 1024 * 1024;
const KEEP_DAYS = 30;

function dbConfig() {
  return {
    url: process.env.KV_REST_API_URL || process.env.UPSTASH_REDIS_REST_URL,
    token: process.env.KV_REST_API_TOKEN || process.env.UPSTASH_REDIS_REST_TOKEN,
  };
}

async function redis(command) {
  const { url, token } = dbConfig();
  if (!url || !token) throw new Error('database variables are missing on the server');
  const r = await fetch(url, {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    body: JSON.stringify(command),
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error) throw new Error(j.error || 'database answered ' + r.status);
  return j.result;
}

function sameSecret(given, secret) {
  const a = Buffer.from(String(given));
  const b = Buffer.from(String(secret));
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

function send(res, code, body) {
  res.statusCode = code;
  res.setHeader('X-Goal-Api', '1');
  res.setHeader('Cache-Control', 'no-store');
  if (body === undefined) return res.end();
  res.setHeader('Content-Type', 'application/json');
  res.end(typeof body === 'string' ? body : JSON.stringify(body));
}

module.exports = async function handler(req, res) {
  const secret = process.env.TRACKER_KEY;
  if (!secret) return send(res, 500, { error: 'TRACKER_KEY is not set on the server' });
  if (!sameSecret(req.headers['x-tracker-key'] || '', secret)) {
    return send(res, 401, { error: 'access key missing or wrong' });
  }
  try {
    if (req.method === 'GET') {
      const value = await redis(['GET', DATA_KEY]);
      if (value == null) return send(res, 404, { error: 'no data yet' });
      return send(res, 200, value);
    }
    if (req.method === 'PUT') {
      let body = req.body;
      if (Buffer.isBuffer(body)) body = body.toString('utf8');
      if (typeof body === 'string') {
        try { body = JSON.parse(body); } catch (e) { return send(res, 400, { error: 'not JSON' }); }
      }
      if (!body || typeof body !== 'object' || !body.days || typeof body.days !== 'object') {
        return send(res, 400, { error: 'not tracker data' });
      }
      const text = JSON.stringify(body);
      if (text.length > MAX_BYTES) return send(res, 413, { error: 'too large' });
      await redis(['SET', DATA_KEY, text]);
      // one snapshot per day, kept for 30 days, so a bad edit can be rolled back
      const day = new Date().toISOString().slice(0, 10);
      await redis(['SET', DATA_KEY + ':day:' + day, text, 'EX', String(KEEP_DAYS * 86400)]);
      return send(res, 204);
    }
    res.setHeader('Allow', 'GET, PUT');
    return send(res, 405, { error: 'method not allowed' });
  } catch (e) {
    return send(res, 500, { error: String((e && e.message) || e) });
  }
};
