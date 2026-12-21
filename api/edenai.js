const EDENAI_API_URL = 'https://api.edenai.run/v3';
const MAX_REQUEST_BYTES = 1_000_000;

module.exports = async function handler(req, res) {
    res.setHeader('Cache-Control', 'no-store');

    const resource = req.query?.resource;
    const isModelList = resource === 'models' && req.method === 'GET';
    const isChatCompletion = resource === 'chat' && req.method === 'POST';

    if (!isModelList && !isChatCompletion) {
        res.setHeader('Allow', 'GET, POST');
        return res.status(405).json({ error: { message: 'Unsupported Eden AI resource or HTTP method' } });
    }

    const authorization = req.headers.authorization;
    if (typeof authorization !== 'string' || !authorization.startsWith('Bearer ') || !authorization.slice(7).trim()) {
        return res.status(401).json({ error: { message: 'An Eden AI API key is required' } });
    }

    const body = isChatCompletion
        ? (typeof req.body === 'string' ? req.body : JSON.stringify(req.body))
        : undefined;
    if (isChatCompletion && (!body || Buffer.byteLength(body, 'utf8') > MAX_REQUEST_BYTES)) {
        return res.status(413).json({ error: { message: 'Request body is too large or empty' } });
    }

    const upstreamUrl = isModelList
        ? `${EDENAI_API_URL}/models?view=models`
        : `${EDENAI_API_URL}/chat/completions`;

    try {
        const upstream = await fetch(upstreamUrl, {
            method: isModelList ? 'GET' : 'POST',
            headers: {
                Authorization: authorization,
                ...(isChatCompletion ? { 'Content-Type': 'application/json' } : {})
            },
            ...(body ? { body } : {})
        });
        const responseBody = await upstream.text();

        res.setHeader('Content-Type', upstream.headers.get('content-type') || 'application/json');
        return res.status(upstream.status).send(responseBody);
    } catch (error) {
        return res.status(502).json({ error: { message: 'Unable to reach the Eden AI API' } });
    }
};
