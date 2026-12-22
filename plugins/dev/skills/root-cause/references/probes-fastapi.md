# Probes for FastAPI

## Run it under a debugger
Make the app start when the file is run directly, so an editor's debugger can launch it and stop
at breakpoints:

```python
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
```
In VS Code: Python: Current File. In PyCharm: Run, Debug, the file. Importing the module elsewhere
does not start the server. Do not commit a `0.0.0.0` host for debugging.

## Reproduce through the app, not around it
`fastapi.testclient.TestClient(app)` sends real requests through routing, validation and
dependencies, so a failing request becomes a test in a few lines:

```python
client = TestClient(app)
r = client.post("/orders", json={"items": [{"sku": "A1", "qty": 0}]})
assert r.status_code == 422, r.json()
```

## Replace a dependency for one test
`app.dependency_overrides` is a dict from the original dependency to its replacement. Set it in
the test and clear it at the end, or another test inherits it (a classic polluter):

```python
app.dependency_overrides[get_rates] = lambda: {"EUR": 1.0857}
try:
    ...
finally:
    app.dependency_overrides = {}
```

## Common causes
- **The server stalls under load**: blocking work (a sync HTTP client, `time.sleep`, a sync
  database driver) inside an `async def` path operation blocks the event loop. Use `def` for that
  path operation (FastAPI runs it in a thread pool) or an async client.
- **422 instead of the handler running**: the request body or query does not match the model.
  Print `r.json()["detail"]`: it names the field and the reason.
- **A value differs per request**: check what the dependency caches and its scope; a dependency
  used twice in one request is called once by default.
