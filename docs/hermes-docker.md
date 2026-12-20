# Use kjv-mcp with Hermes in Docker

Build and test the database on the host using the [README](../README.md).
Hermes launches the server over standard input and output inside its container.
No HTTP endpoint or published port is needed.

## Mount the project

Add this entry to the existing Hermes service's volumes in Compose.
Replace the host path with the absolute path to your checkout.

```yaml
volumes:
  - /absolute/path/to/kjv-mcp:/opt/kjv-mcp:ro
```

For Docker CLI deployments, add the following option before the image name
in your existing launch command.

```sh
--mount type=bind,src=/absolute/path/to/kjv-mcp,dst=/opt/kjv-mcp,readonly
```

Keep existing data mounts, environment and startup options. Back up the
active profile and preserve any container-only changes before recreating
the Hermes container. A restart alone cannot add a mount. Only mount a
trusted checkout because Hermes will execute its Python code.

## Check the runtime

Replace `hermes-agent` with your container name. Run the tests as the
Hermes service user if the container defaults to root.

```sh
docker exec -w /opt/kjv-mcp hermes-agent /opt/kjv-mcp/.venv/bin/python -m unittest -v
```

Host virtual environments can depend on a specific interpreter, architecture
and shared libraries. If the test fails, try the image's Python with the
same MCP SDK version specified in requirements.txt.

```sh
docker exec -w /opt/kjv-mcp hermes-agent python -m unittest -v
```

If necessary, build a derived image with a dedicated environment. Use the
same base image as your deployment. From the project root, send only the
requirements file as build context.

```sh
build_dir=$(mktemp -d)
cp requirements.txt "$build_dir/"
docker build -t hermes-with-kjv -f - "$build_dir" <<'DOCKERFILE'
FROM nousresearch/hermes-agent:stable
COPY requirements.txt /tmp/kjv-requirements.txt
RUN python -m venv /opt/kjv-env && /opt/kjv-env/bin/python -m pip install -r /tmp/kjv-requirements.txt
DOCKERFILE
```

Recreate the service with that image and the same read-only mount. Repeat
the tests with `/opt/kjv-env/bin/python` and use that path below.

## Enable the connector

Merge this entry under the existing `mcp_servers` key in the active Hermes
profile's config.yaml. Set command to the interpreter that passed the tests.
For a native installation, use the actual host paths instead.

```yaml
mcp_servers:
  kjv:
    command: /opt/kjv-mcp/.venv/bin/python
    args:
      - /opt/kjv-mcp/server.py
    enabled: true
```

Restart Hermes to load the profile, then check discovery.

```sh
docker exec hermes-agent hermes mcp test kjv
```

Expect ten tools. Ask Hermes to call `get_verse` for John 3:16 and
`count_word` for love. The latter should report 311 occurrences in
281 matching verses. If you mounted the checkout at its original host
path, use that path in every command and profile entry instead of
`/opt/kjv-mcp`.
