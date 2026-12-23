const COARENA_API_URL = 'https://coarena.ai/api/v1/chat/completions';
const COARENA_MODELS_URL = 'https://coarena.ai/api/v1/models';
const MAX_REQUEST_BYTES = 1_000_000;

module.exports = async function handler(req, res) {
    res.setHeader('Cache-Control', 'no-store');

    const url = new URL(req.url, 'http://localhost');
    const resource = url.searchParams.get('resource') || 'chat';

    const authorization = req.headers.authorization;
    if (typeof authorization !== 'string' || !authorization.startsWith('Bearer ') || !authorization.slice(7).trim()) {
        return res.status(401).json({ error: { message: 'A Coarena API key is required' } });
    }

    if (resource === 'models') {
        if (req.method !== 'GET') {
            res.setHeader('Allow', 'GET');
            return res.status(405).json({ error: { message: 'Method not allowed' } });
        }
        try {
            const upstream = await fetch(COARENA_MODELS_URL, {
                headers: { Authorization: authorization }
            });
            const responseBody = await upstream.text();
            res.setHeader('Content-Type', upstream.headers.get('content-type') || 'application/json');
            return res.status(upstream.status).send(responseBody);
        } catch (_) {
            return res.status(502).json({ error: { message: 'Unable to reach the Coarena API' } });
        }
    }

    if (req.method !== 'POST') {
        res.setHeader('Allow', 'POST');
        return res.status(405).json({ error: { message: 'Method not allowed' } });
    }

    const body = typeof req.body === 'string' ? req.body : JSON.stringify(req.body);
    if (!body || Buffer.byteLength(body, 'utf8') > MAX_REQUEST_BYTES) {
        return res.status(413).json({ error: { message: 'Request body is too large or empty' } });
    }

    try {
        const upstream = await fetch(COARENA_API_URL, {
            method: 'POST',
            headers: {
                Authorization: authorization,
                'Content-Type': 'application/json'
            },
            body
        });

        res.setHeader('Content-Type', upstream.headers.get('content-type') || 'application/json');
        res.status(upstream.status);

        if (upstream.body && typeof upstream.body.getReader === 'function') {
            const reader = upstream.body.getReader();
            const pump = async () => {
                try {
                    while (true) {
                        const { done, value } = await reader.read();
                        if (done) break;
                        res.write(Buffer.from(value));
                    }
                    res.end();
                } catch (_) {
                    res.end();
                }
            };
            pump();
            return;
        }

        const responseBody = await upstream.text();
        return res.send(responseBody);
    } catch (error) {
        if (!res.headersSent) {
            return res.status(502).json({ error: { message: 'Unable to reach the Coarena API' } });
        }
        res.end();
    }
};
