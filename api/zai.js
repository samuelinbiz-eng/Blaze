const ZAI_API_URL = 'https://api.z.ai/api/paas/v4/chat/completions';
const MAX_REQUEST_BYTES = 1_000_000;

module.exports = async function handler(req, res) {
    res.setHeader('Cache-Control', 'no-store');

    if (req.method !== 'POST') {
        res.setHeader('Allow', 'POST');
        return res.status(405).json({ error: { message: 'Method not allowed' } });
    }

    const authorization = req.headers.authorization;
    if (typeof authorization !== 'string' || !authorization.startsWith('Bearer ') || !authorization.slice(7).trim()) {
        return res.status(401).json({ error: { message: 'A Z.ai API key is required' } });
    }

    const body = typeof req.body === 'string' ? req.body : JSON.stringify(req.body);
    if (!body || Buffer.byteLength(body, 'utf8') > MAX_REQUEST_BYTES) {
        return res.status(413).json({ error: { message: 'Request body is too large or empty' } });
    }

    try {
        const upstream = await fetch(ZAI_API_URL, {
            method: 'POST',
            headers: {
                Authorization: authorization,
                'Content-Type': 'application/json'
            },
            body
        });

        // Streamer la réponse upstream vers le client si possible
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
            return res.status(502).json({ error: { message: 'Unable to reach the Z.ai API' } });
        }
        res.end();
    }
};
