-- A run is a separate user or scheduler invocation. A retry within a run is not new usage.
WITH runs AS (
    SELECT CAST(date AS DATE) AS day, run, exported, notes, status,
           row_number() OVER (PARTITION BY date ORDER BY run DESC) AS most_recent,
           lag(status) OVER (PARTITION BY date ORDER BY run) AS previous_status
    FROM read_csv(?, header = true, columns = {
        'date':'VARCHAR', 'run':'INTEGER', 'exported':'INTEGER', 'notes':'INTEGER', 'status':'VARCHAR'
    })
)
SELECT strftime(day, '%Y-%m-%d') AS date,
       count(*) AS runs,
       sum(exported) AS exports,
       max(notes) AS peak_notes,
       count(*) FILTER (WHERE status = 'browser_disconnected') AS disconnected,
       count(*) FILTER (WHERE status = 'upload_failed') AS failures,
       count(*) FILTER (WHERE status = 'upload_success') AS uploads,
       count(*) FILTER (WHERE status = 'duplicate_skipped') AS duplicates,
       count(*) FILTER (WHERE status = 'incomplete') AS incomplete,
       count(*) FILTER (WHERE previous_status = 'upload_failed' AND status = 'upload_success') AS next_run_recovery,
       max(status) FILTER (WHERE most_recent = 1) AS final_status
FROM runs
GROUP BY day
ORDER BY day;
