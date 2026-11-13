-- Add an explicit unstudied state; retain all existing records.
CREATE TABLE vocabulary_v2 (
    word TEXT NOT NULL PRIMARY KEY CHECK (length(word) BETWEEN 1 AND 64),
    translation_zh TEXT NOT NULL CHECK (length(CAST(translation_zh AS BLOB)) BETWEEN 1 AND 1024),
    status TEXT NOT NULL CHECK (status IN ('unseen', 'familiar', 'unsure', 'forgotten')),
    reviewed_at_ms INTEGER NOT NULL CHECK (reviewed_at_ms BETWEEN 1000000000000 AND 9999999999999),
    operation_id TEXT NOT NULL
) STRICT;
INSERT INTO vocabulary_v2 SELECT * FROM vocabulary;
DROP TABLE vocabulary;
ALTER TABLE vocabulary_v2 RENAME TO vocabulary;
