# Backup and Recovery

## Purpose
ExampleCo keeps backups of production data so the data can be restored after deletion, corruption, or a service failure.

## Backup schedule
Production database backups are taken automatically every day. Backups are stored in a separate location from the primary systems. A failed backup job alerts the operations on-call.

## Retention
Daily backups are retained for 30 days. One backup from each month is retained for one year. Backups older than the retention period are deleted.

## Recovery testing
Every quarter, operations restores a production backup into a non-production environment and checks that the restored data is usable. The test records the date, which backup was used, and whether the restore succeeded. A failed restore test is fixed before the next quarter.
