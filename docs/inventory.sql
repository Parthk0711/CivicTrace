-- Works before or after the upgrade. Run only on the intended isolated PostgreSQL demo.
BEGIN READ ONLY;
SELECT id, category_id, department_id, state,
       (to_timestamp(created_at) AT TIME ZONE 'UTC')::date AS submitted_day,
       CASE WHEN prediction->>'source'='synthetic scenario' THEN 'legacy seed candidate'
            WHEN prediction->>'source'='pune-v2' THEN 'current demo'
            ELSE 'unclassified - confirm with owner' END AS origin
FROM complaints
ORDER BY id;
ROLLBACK;
