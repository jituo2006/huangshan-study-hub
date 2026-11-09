CREATE TABLE vocabulary (
    word TEXT NOT NULL PRIMARY KEY CHECK (length(word) BETWEEN 1 AND 64),
    translation_zh TEXT NOT NULL CHECK (length(CAST(translation_zh AS BLOB)) BETWEEN 1 AND 1024),
    status TEXT NOT NULL CHECK (status IN ('familiar', 'unsure', 'forgotten')),
    reviewed_at_ms INTEGER NOT NULL CHECK (reviewed_at_ms BETWEEN 1000000000000 AND 9999999999999),
    operation_id TEXT NOT NULL
) STRICT;
