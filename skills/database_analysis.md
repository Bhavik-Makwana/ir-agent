---
name: database_analysis
description: Analyzes database performance bottlenecks like connection limits and slow queries.
---
# Database Analysis Skill

When analyzing database performance issues, follow this strict workflow:
1.  **Connections:** First, check if the connection pool is exhausted. High connection counts often precede latency spikes.
2.  **Resource Contention:** Check CPU and Memory utilization on the database node.
3.  **Query Performance:** Look for "slow query" or "timeout" in the logs.
4.  **Topology:** Always use `add_edge` to map which service depends on this specific database.
