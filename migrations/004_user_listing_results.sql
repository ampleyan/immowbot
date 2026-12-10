CREATE TABLE user_listing_results (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    listing_id BIGINT NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    first_seen_at TIMESTAMPTZ NOT NULL,
    hidden BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (user_id, listing_id)
);

CREATE TABLE run_listing_results (
    run_id BIGINT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    listing_id BIGINT NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    version_id BIGINT NOT NULL REFERENCES listing_versions(id) ON DELETE CASCADE,
    PRIMARY KEY (run_id, listing_id)
);

CREATE FUNCTION backfill_listing_results() RETURNS void LANGUAGE sql AS $$
INSERT INTO run_listing_results (run_id, listing_id, version_id)
SELECT run_id, listing_id, MAX(id) FROM listing_versions GROUP BY run_id, listing_id ON CONFLICT DO NOTHING;

INSERT INTO user_listing_results (user_id, listing_id, first_seen_at)
SELECT s.user_id, lv.listing_id, MIN(lv.observed_at)
FROM listing_versions lv
JOIN runs r ON r.id = lv.run_id
JOIN searches s ON s.id = r.search_id
JOIN users u ON u.id = s.user_id
GROUP BY s.user_id, lv.listing_id ON CONFLICT DO NOTHING;

INSERT INTO user_listing_results (user_id, listing_id, first_seen_at)
SELECT u.id, l.id, l.first_seen_at
FROM (
    SELECT p.user_id, i.source, i.source_listing_id FROM list_items i
    JOIN property_lists p ON p.id = i.list_id
    UNION
    SELECT user_id, source, source_listing_id FROM property_notes
    UNION
    SELECT user_id, source, source_listing_id FROM listing_workflow
    UNION
    SELECT user_id, source, source_listing_id FROM listing_interactions
) saved
JOIN users u ON u.id = saved.user_id
JOIN listings l ON l.source = saved.source AND l.source_listing_id = saved.source_listing_id
ON CONFLICT DO NOTHING;
$$;

SELECT backfill_listing_results();
