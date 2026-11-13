const encoder = new TextEncoder();
const fields = ["word", "translation_zh", "status", "reviewed_at_ms", "operation_id"];
const states = new Set(["unseen", "familiar", "unsure", "forgotten"]);
const writeWord = `
    INSERT INTO vocabulary (word, translation_zh, status, reviewed_at_ms, operation_id)
    VALUES (?, ?, ?, ?, ?)
    ON CONFLICT(word) DO UPDATE SET translation_zh=excluded.translation_zh,
        status=excluded.status, reviewed_at_ms=excluded.reviewed_at_ms, operation_id=excluded.operation_id
    WHERE (excluded.reviewed_at_ms, excluded.operation_id) >
          (vocabulary.reviewed_at_ms, vocabulary.operation_id)
`;

function json(value, status = 200) {
    return Response.json(value, {status, headers: {"Cache-Control": "no-store"}});
}

async function readRecord(request) {
    const reader = request.body?.getReader();
    if (!reader) return null;
    const buffer = new Uint8Array(8192);
    let size = 0;
    while (true) {
        const {done, value} = await reader.read();
        if (done) break;
        if (size + value.length > buffer.length) {
            await reader.cancel();
            return null;
        }
        buffer.set(value, size);
        size += value.length;
    }
    return JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(buffer.subarray(0, size)));
}

function valid(record) {
    return record && typeof record === "object"
        && Object.keys(record).length === fields.length && fields.every(key => Object.hasOwn(record, key))
        && typeof record.word === "string" && record.word.length <= 64
        && /^[a-z]+(?:['-][a-z]+)*$/.test(record.word) && record.word === record.word.trim()
        && typeof record.translation_zh === "string" && /\p{Script=Han}/u.test(record.translation_zh)
        && encoder.encode(record.translation_zh).length <= 1024
        && states.has(record.status)
        && Number.isSafeInteger(record.reviewed_at_ms)
        && record.reviewed_at_ms >= 1000000000000 && record.reviewed_at_ms <= 9999999999999
        && typeof record.operation_id === "string" && /^[A-Za-z0-9._:-]{1,96}$/.test(record.operation_id)
        && record.operation_id === record.operation_id.trim();
}

export default {
    async fetch(request, env) {
        if (new URL(request.url).pathname !== "/v1/vocabulary") return json({error: "not_found"}, 404);
        if (request.method !== "PUT") return json({error: "method_not_allowed"}, 405);

        const secret = env.STUDYHUB_VOCAB_TOKEN;
        if (!secret || !/^[0-9a-f]{64}$/.test(secret)) return json({error: "unavailable"}, 503);
        const supplied = encoder.encode(request.headers.get("Authorization") ?? "");
        const expected = encoder.encode(`Bearer ${secret}`);
        if (supplied.length !== expected.length || !crypto.subtle.timingSafeEqual(supplied, expected)) {
            return json({error: "unauthorized"}, 401);
        }

        let record;
        try {
            record = await readRecord(request);
        } catch {
            return json({error: "invalid_record"}, 400);
        }
        if (!valid(record)) return json({error: "invalid_record"}, 400);

        try {
            const result = await env.DB.prepare(writeWord).bind(...fields.map(key => record[key])).run();
            if (!result.success) return json({error: "unavailable"}, 503);
            return json({operation_id: record.operation_id});
        } catch {
            return json({error: "unavailable"}, 503);
        }
    },
};
