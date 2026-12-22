# Flaky bugs

A test that fails one run in twenty is still a bug, and the fix is only proven by a measured
rate: before and after, over the same number of runs.

## Measure
```bash
python3 <skill folder>/scripts/run_n.py -n 50 -- python3 -m pytest tests/test_queue.py -q
# ..F.......F.............F.........................
# 3 of 50 runs failed (6%) in 41.2s
```
After the fix, the same command must show 0 of 50. A rate that only drops (6% to 2%) means the
cause is still there.

## Common causes
| Cause | Sign | Fix at the source |
|---|---|---|
| **Waiting a fixed time** (`sleep(0.05)`, `setTimeout(…, 50)`) for something to happen | fails more on a busy machine | wait for the condition itself, with a time limit |
| **State left by another test** (a module-level cache, a global, a file, a database row) | passes alone, fails in the suite | find it with `find_polluter.py`, then reset that state where it is made |
| **Order of results** (sets, dict iteration in old runtimes, unordered SQL, parallel tasks) | the values are right, the order is not | sort, or assert on contents rather than order |
| **The clock** (midnight, month end, time zones, DST) | fails at certain times of day | pass the clock in, pin it in the test |
| **Random data without a seed** | fails for some generated inputs | log the seed on failure, fix the seed, then fix the case it found |
| **Real network or service** | fails when the service is slow | a recorded response at the boundary |

## Wait for the condition, not the time
```python
def wait_until(check, timeout=2.0, every=0.01):
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"condition not met within {timeout}s")
        time.sleep(every)

wait_until(lambda: queue.processed == 3)
```
```ts
await expect.poll(() => queue.processed, { timeout: 2000 }).toBe(3);   // Vitest
await waitFor(() => expect(queue.processed).toBe(3));                  // Testing Library
```
The time limit only bounds a real failure; a passing run returns as soon as the condition holds.

## Find the test that pollutes
```bash
python3 <skill folder>/scripts/find_polluter.py \
  --target tests/test_report.py::test_totals \
  --cmd "python3 -m pytest -p no:randomly -q {tests}" \
  --candidates-file /tmp/earlier-tests.txt
```
List the tests that run before the target in the failing order (`pytest --collect-only -q` gives
ids). The script needs about log2(N) + 2 runs and prints the one test after which the target
fails. Then find what that test leaves behind, and reset it where it is created, not in the
target.
