# Crossing over stdio on Linux

Use this CPU image to run a local MCP server for one trusted client. It includes the
procedural renderer, editing tools and FFmpeg. The connected client supplies direction
and narration. Model weights, the remote OAuth gateway and ComfyUI are separate.
The container has no public port. Its default `rapido` catalog is a shorter tool list,
not a permission boundary.

## Build and verify

Start in a clean public checkout on Linux x86-64 with Docker and BuildKit.
Keep credentials, local media and private code outside the checkout. The
[Dockerfile-specific ignore file](https://docs.docker.com/build/concepts/context/#dockerignore-files)
selects source files for this build. The build needs network access to Docker Hub,
Debian and PyPI. No GPU or host Python installation is required.

```sh
docker build --platform linux/amd64 --pull -f instalacao/Dockerfile -t crossing-stdio:local .
docker run --rm --init --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges=true --pids-limit 256 --cpus 4 --memory 4g \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,size=1g \
  --entrypoint python crossing-stdio:local -IB exemplos/benchmark.py --case cpu
```

The build checks imports and validates an MCP request offline. The second command
renders two CPU shots in temporary storage, verifies 96 frames at 24 fps and checks
the output digest. Expect a JSON report with `"status": "completed"`. A successful
CPU test says nothing about GPU inference.

## Connect an MCP client

Create a dedicated volume with `docker volume create crossing-media`. The first mount
must use a new, empty volume so Docker can initialize its permissions from the image.
Paste the following entry into a client that supports the `mcpServers` JSON format.

```json
{
  "mcpServers": {
    "crossing": {
      "command": "docker",
      "args": [
        "run", "--rm", "--init", "-i", "--network", "none", "--read-only",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges=true",
        "--pids-limit", "256", "--cpus", "4", "--memory", "4g",
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=1g",
        "--mount", "type=volume,src=crossing-media,dst=/data",
        "crossing-stdio:local"
      ]
    }
  }
}
```

Keep stdin open with `-i` and omit `-t`. Ask the client to call `perfil_crossing`
and preflight a two-second supernova with `produzir_autonomo` and
`validar_apenas=true`. For the full catalog, request `perfil_crossing` with
`modo="completo"` and refresh the list of tools. Keep the client connected while
jobs run. Closing stdio stops the container and can interrupt a render.

The server runs as UID and GID 10001. The library is under `/data/media`.
Use one private volume per client and only one active server per volume.
Back up the volume before upgrades. The example [resource limits](https://docs.docker.com/engine/containers/run/)
are starting values for small CPU jobs. Increase them for larger requests and
monitor disk space separately. Keep the Docker socket and host secrets out of the
container. To upgrade, rebuild the image, verify it and reconnect using the same volume.

## Maintain the wheel lock

The image pins a Linux amd64 Python manifest and [requires hashes](https://pip.pypa.io/en/stable/topics/secure-installs/)
for direct and transitive wheels. Debian system packages receive repository updates
at build time. The image is not byte-for-byte reproducible. Review and refresh the
base digest and dependency versions for security updates.

After editing `ponte/requirements.txt`, use the same image to resolve a candidate.
The utility runs pip in dry-run mode and prints a lock for review. It does not
install wheels or overwrite the checked-in file.

```sh
base=$(awk '/^FROM / {print $2; exit}' instalacao/Dockerfile)
candidate=$(mktemp)
docker run --rm --platform linux/amd64 --user 10001:10001 --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,size=1g --cap-drop ALL \
  --security-opt no-new-privileges=true \
  --mount "type=bind,src=$PWD/ponte/requirements.txt,dst=/src/ponte/requirements.txt,readonly" \
  --mount "type=bind,src=$PWD/instalacao/docker_lock.py,dst=/src/instalacao/docker_lock.py,readonly" \
  "$base" python -IB /src/instalacao/docker_lock.py > "$candidate" &&
  diff -u instalacao/docker-linux-py312.txt "$candidate"
```

Check package provenance and wheel hashes before replacing the lock. A diff
returns exit code 1 when the files differ. Discard a failed or empty candidate.
Run `python -IB instalacao/test_docker.py`, rebuild with `--no-cache` and repeat
the CPU test after every change. Remove the temporary candidate when finished.
