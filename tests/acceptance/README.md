# Archive proposal acceptance

Run the public, synthetic archive checks with the existing environment from the repository root. These explicit probes supplement the normal application suite. The five original modules remain unmodified.

```sh
ROUND2_RESTORED_LEDGER=tests/acceptance/restored_routes.tsv \
  env -u DATA_SOURCE python -m pytest tests/acceptance/archive_round2.py tests/test_archive*.py -q
```

The baseline accounts for all 203 originally disabled methods and paths. The ledger names each restored method, path, policy category and positive and foreign-archive control. The public media allowlist and route policy are a proposal pending owner review. The tests exercise HTTP and local transport doubles. A local lock cannot enforce a production transaction across processes.
