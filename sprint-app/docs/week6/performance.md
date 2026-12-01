# Week 6 Index & `EXPLAIN ANALYZE` Results (`sPrint`)

The development database contained 200,006 tickets. The 200,000 practice tickets were inserted only for this measurement and were removed with the database rebuild in the reset step.

## Before: `Parallel Seq Scan`

```text
Gather Merge  (cost=6508.44..7019.01 rows=4376 width=12) (actual time=57.121..60.971 rows=5079 loops=1)
  Workers Planned: 2
  Workers Launched: 2
  Buffers: shared hit=4225
  ->  Sort  (cost=5508.42..5513.89 rows=2188 width=12) (actual time=16.782..16.915 rows=1693 loops=3)
        Sort Key: created_at, id
        Sort Method: quicksort  Memory: 161kB
        Buffers: shared hit=4225
        Worker 0:  Sort Method: quicksort  Memory: 94kB
        Worker 1:  Sort Method: quicksort  Memory: 97kB
        ->  Parallel Seq Scan on tickets  (cost=0.00..5387.04 rows=2188 width=12) (actual time=0.038..15.843 rows=1693 loops=3)
              Filter: ((service_id = 1) AND ((status)::text = 'waiting'::text))
              Rows Removed by Filter: 64976
              Buffers: shared hit=4137
Planning:
  Buffers: shared hit=101
Planning Time: 0.645 ms
Execution Time: 61.331 ms
```

Before the migration, PostgreSQL scanned the table in parallel, discarded roughly 195,000 nonmatching rows across the worker result set, and sorted the 5,079 matching rows by `created_at, id`.

## After: `ix_tickets_waiting`

The migration added `ix_tickets_waiting` as a partial, composite B-tree index:

```sql
CREATE INDEX ix_tickets_waiting
ON tickets (service_id, created_at)
WHERE status = 'waiting';
```

The cold-cache run used `ix_tickets_waiting`, but it took 240.940 ms. After repeated runs warmed the cache, PostgreSQL used the partial index and produced:

```text
Sort  (cost=4885.58..4898.71 rows=5251 width=12) (actual time=6.810..7.056 rows=5079 loops=1)
  Sort Key: created_at, id
  Sort Method: quicksort  Memory: 351kB
  Buffers: shared hit=2943
  ->  Bitmap Heap Scan on tickets  (cost=124.98..4561.12 rows=5251 width=12) (actual time=0.728..5.786 rows=5079 loops=1)
        Recheck Cond: ((service_id = 1) AND ((status)::text = 'waiting'::text))
        Heap Blocks: exact=2916
        Buffers: shared hit=2937
        ->  Bitmap Index Scan on ix_tickets_waiting  (cost=0.00..123.67 rows=5251 width=0) (actual time=0.435..0.435 rows=5079 loops=1)
              Index Cond: (service_id = 1)
              Buffers: shared hit=21
Planning:
  Buffers: shared hit=157
Planning Time: 0.350 ms
Execution Time: 7.324 ms
```

## Comparison

After warm-up, execution time dropped from **61.331 ms** to **7.324 ms** (about **88%**, or roughly 8.4x faster). The after plan changed from a parallel sequential scan to `Bitmap Index Scan on ix_tickets_waiting`, matching the equality predicate on `service_id` and the FIFO sort on `created_at`.

The partial index is smaller than an index over every ticket because it stores only `waiting` rows. Its column order is intentional: `service_id` is the equality filter and `created_at` is the sort key. It therefore supports the waiting line and queue-position queries better than separate unrelated indexes.
