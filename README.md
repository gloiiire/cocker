# cocker

**A Docker-compatible container engine for Apple Silicon.** Each container runs
in its own lightweight Linux VM, started through Apple's
`Virtualization.framework`. No Docker Desktop, no x86 emulation.

| | |
|---|---|
| version | **1.2.0.2** — see [`CHANGELOG.md`](CHANGELOG.md) |
| install | `brew install gloiiire/cocker/cocker`, then `cocker daemon init` |
| runs on | Apple Silicon, macOS 14 Sonoma or later |
| written in | Swift; `cocker-init`, the PID 1 inside each VM, in C |
| licence | MIT |

---

## Why this one

`apple/container` has more resources than this project ever will. cocker owns
three things it does not.

- **Projects that live in iCloud Drive.** Builds download missing files first
  and work on a staged copy; `compose watch` hot-reloads through FSEvents. See
  [iCloud Drive projects](#icloud-drive-projects).
- **The Docker Engine API on a Unix socket.** `docker`, `docker compose`, IDE
  plugins and CI runners work unmodified. See
  [Docker compatibility](#docker-compatibility).
- **Named volumes are real block devices.** postgres, mysql and redis fail on a
  shared folder (chown `EPERM`, `lost+found`, inode churn). cocker gives each
  named volume its own ext4 disk, attached as a virtio block device.

---

## How it works

Three kinds of client reach one daemon, `cockerd`. The daemon asks
`Virtualization.framework` for one VM per container.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/architecture-dark.svg">
  <img src="docs/diagrams/architecture-light.svg" alt="Three clients talk to cocker: the cocker CLI; Docker clients such as the docker CLI, docker compose and IDEs; and cocker-mcp, a bridge for AI agents. The cocker CLI speaks cocker's own protocol on ~/.cocker/cocker.sock. Docker clients speak the Docker Engine API on ~/.cocker/docker.sock. cocker-mcp uses docker.sock, and cocker.sock for compose and system calls. An optional TCP port 2376, with mutual TLS, also reaches the daemon. All of them lead to cockerd, one daemon per user, which holds images, volumes, networks, compose, DNS, the L2 switch and the port relays. cockerd configures and starts Virtualization.framework, Apple's hypervisor API, which boots one Linux VM per container, with cocker-init running as PID 1.">
</picture>

| piece | what it is |
|---|---|
| `cocker` | the CLI you type |
| `cockerd` | the daemon; owns every container, image, volume and network |
| `cocker-init` | PID 1 inside each VM: mounts, network, capabilities, `USER` |
| `cocker-portfwd` | one small relay per published port |
| `cocker-mcp` | exposes cockerd to MCP clients such as Claude Desktop |

### Inside one container

A container is a VM, not a process sharing the Mac's kernel. It boots its own
Linux kernel: the one `apple/container` ships.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/container-vm-dark.svg">
  <img src="docs/diagrams/container-vm-light.svg" alt="On the Mac, under ~/.cocker, sit five things: the kernel folder, holding the Linux kernel from apple/container and an initrd that contains cocker-init; the image layers, unpacked as a directory; a named volume, stored as one ext4 disk image; a bind mount, which is any folder on the Mac; and cockerd. The kernel folder boots a Linux kernel inside the VM, which starts cocker-init as PID 1. cocker-init receives the image layers and bind mounts over virtiofs, a shared folder, and the named volume over virtio-blk, a real block device. cockerd reaches cocker-init over vsock for exec and DNS. cocker-init then starts your process and reports its exit code.">
</picture>

| how a path reaches the VM | used for | why |
|---|---|---|
| virtiofs (shared folder) | the image's filesystem, bind mounts | edits on the Mac show up at once |
| virtio-blk (block device) | named volumes | databases need a real filesystem |
| vsock (host ↔ VM socket) | `exec`, DNS queries | works where the macOS sandbox blocks network sockets |

### Networking

Every container has two network cards. `eth0` reaches the internet through
Apple's NAT. `eth1` plugs into a switch inside cockerd: that is how containers
reach each other.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/network-dark.svg">
  <img src="docs/diagrams/network-light.svg" alt="Your browser opens localhost:8080. Because the container was run with -p 8080:80, cocker-portfwd, one per published port on the Mac, accepts the connection and hands it to /usr/bin/nc, an Apple-signed relay, which reaches the container's eth0 through Apple's NAT network, 192.168.64.0/24. Three containers are shown: web and api on the network front, db on the network back. Each one also has eth1, plugged into an L2 switch inside cockerd; frames never cross from one network to another. api asks the DNS resolver inside cockerd over vsock; the resolver only answers names on the asker's own network.">
</picture>

- **Networks isolate.** The switch drops frames between two networks, even when
  a container already knows the other's address.
- **Names resolve per network.** `db` resolves from `back`, not from `front`.
- **The relay goes through `/usr/bin/nc` on purpose.** macOS blocks
  `connect()` to the VM subnet from binaries Apple did not sign; its own `nc`
  is allowed.
- **No DHCP lease pool.** cocker assigns each `eth0` address itself, so the
  ~256-lease ceiling of macOS's `bootpd` does not apply.

---

## What 1.0 promises

Stated in full in [`docs/ROADMAP-1.0.md`](docs/ROADMAP-1.0.md).

1. **cocker never reports success for something that failed.**
2. **A Docker client that works against Docker works against cocker, or fails
   loudly.** An honest `501` is fine; a wrong-shaped answer is not.
3. **Your data survives.** Named volumes are not unmounted, corrupted by a
   second writer, or deleted under a running container.
4. **The documented surface is the real surface**, and the shipped release was
   tested.

For all of 1.x: Docker Engine API floor **v1.41**, stable CLI flag meanings,
and `~/.cocker/state.json` migrates forward. Downgrades are not supported.

Versions read `MAJOR.MINOR.PATCH.BUILD`. A change in `BUILD` alone is a
re-release of the same content: a bottle refresh or a packaging fix.

---

## Install

### Requirements

| need | why |
|---|---|
| Apple Silicon Mac | `Virtualization.framework` runs arm64 Linux guests |
| macOS 14 Sonoma or later | the formula and `Package.swift` both require it |
| Apple's Linux kernel (`container` formula) | cocker boots it; Homebrew installs it for you |
| an Apple Development certificate | recommended, free with any Apple ID; without it `cockerd` stays ad-hoc signed and runs only on the Mac that signed it |

### With Homebrew

```bash
brew tap gloiiire/cocker
brew install cocker
cocker daemon init
```

`cocker daemon init` is the one command to run after installing or upgrading.
It chains three steps, each also available on its own:

| step | command | what it does |
|---|---|---|
| 1 | `cocker daemon resign` | re-signs `cockerd` with your Apple Development certificate |
| 2 | `cocker daemon setup` | links the kernel and copies the initrd into `~/.cocker/kernel/` |
| 3 | `cocker daemon start` | starts the daemon |

Why a separate step: `brew install` runs its hook in a sandbox that cannot
write to `~/.cocker/` or read your keychain. `daemon init` runs in your own
shell, where both are allowed.

### From source

```bash
git clone https://github.com/gloiiire/cocker
cd cocker
./install.sh
```

`install.sh` checks for `zig` and `container` and offers to install them. It
builds the four Swift binaries and `cocker-init`, signs `cockerd`, fills
`~/.cocker/kernel/` and registers a LaunchAgent. It also installs, once per
machine and with one `sudo` prompt, a root helper that clears the macOS DHCP
lease pool; the default network path no longer uses that pool.

Building needs a Swift 5.10 toolchain or later. CI builds with Xcode 16.4.

**A second, disposable install** for hacking on cocker itself:
`SUFFIX=-dev ./install.sh`. Everything gets the suffix, and both daemons run
side by side.

| | default | `SUFFIX=-dev` |
|---|---|---|
| CLI | `cocker` | `cocker-dev` |
| daemon | `cockerd` | `cockerd-dev` |
| MCP server | `cocker-mcp` | `cocker-mcp-dev` |
| data | `~/.cocker/` | `~/.cocker-dev/` |
| launchd label | `com.cocker.cockerd` | `com.cocker.cockerd-dev` |

### Check it

```bash
cocker version        # or cocker -v
cocker daemon status
cocker info
```

---

## Running the daemon

`cockerd` runs until it is stopped, like `dockerd`. Three ways to run it:

| how | command | when |
|---|---|---|
| background | `cocker daemon start` | everyday use |
| launchd service | `brew services start cocker` | start at login, restart on crash |
| foreground | `cockerd` | debugging; Ctrl-C stops it |

```bash
cocker daemon status       # running? pid, uptime, log, socket
cocker daemon logs -f      # follow the log; --no-color to disable colours
cocker daemon restart
cocker daemon stop
```

The log is `~/.cocker/cockerd.log`. It rotates at 10 MiB and keeps five files.
`cocker daemon start` refuses to start a second daemon on a data directory
another one already owns.

---

## Usage

### Containers

```bash
cocker run -d --name web -p 8080:80 nginx:alpine
cocker ps                     # running ones; -a for all
cocker logs -f web
cocker exec -it web sh
cocker cp web:/etc/nginx/nginx.conf ./nginx.conf
cocker stats
cocker port web
cocker stop web
cocker rm web
```

### Images

```bash
cocker pull ubuntu:22.04
cocker build -t myapp .
cocker images
cocker image history myapp
cocker save -o myapp.tar myapp
cocker load -i myapp.tar
cocker login registry.example.com
cocker tag myapp registry.example.com/myapp:v1
cocker push registry.example.com/myapp:v1
cocker image prune
```

When a `Cockerfile` sits in the build context, cocker uses it instead of the
`Dockerfile`. Keep both: CI goes on building the `Dockerfile` with Docker.

### Networks and volumes

```bash
cocker network create back
cocker volume create pgdata
cocker run -d --name db --network back -v pgdata:/var/lib/postgresql/data postgres:16
cocker volume ls
```

`cocker network connect` and `disconnect` move a **stopped** container; on a
running one they refuse rather than pretend.

### Compose

```bash
cocker compose up -d
cocker compose ps
cocker compose logs -f
cocker compose exec web sh
cocker compose down
```

Without `-d`, `compose up` holds the terminal. **`d`** detaches and leaves
everything running; **`q`** or Ctrl-C tears the project down. A piped
`compose up` never tears down on its own.

**Hot reload.** `cocker compose watch` brings the project up, then rebuilds and
restarts a service when its files change.

| command | effect |
|---|---|
| `cocker compose watch` | watch in this terminal |
| `cocker compose watch --detach` | watch in the background |
| `cocker compose watch --attach` | bring a background watch back to this terminal |
| `cocker compose watch --status` | is a background watch running? |
| `cocker compose watch --stop` | stop the background watch |
| `cocker compose watch --debounce-ms 500` | batch changes over 500 ms (default 300) |

### System

```bash
cocker system df
cocker system events
cocker system prune
cocker prune --staging        # also wipes the iCloud staging cache
```

### All commands

`cocker --help` lists the main commands by group. `cocker <command> --help`
documents one. Man pages are named with dots: `man cocker.compose.up`.

| group | commands |
|---|---|
| containers | `run` `ps` `start` `stop` `kill` `restart` `wait` `pause` `unpause` `rm` `rename` `exec` `attach` `logs` `inspect` `top` `stats` `port` `cp` `diff` `commit` `update` |
| images | `pull` `push` `build` `images` `rmi` `tag` `save` `load` `export` `import` `image` `buildx` |
| network & volumes | `network` `volume` |
| orchestration | `compose` |
| iCloud | `icloud` |
| daemon & system | `daemon` `system` `prune` `info` `version` `context` `login` `logout` |
| shell | `shell-completion` `autocomplete` |
| Docker parity, partial | `swarm` `stack` `service` `node` `secret` `config` `plugin` — see the table below |

---

## Docker compatibility

cockerd serves the Docker Engine API on `~/.cocker/docker.sock`. It reports
v1.47 and commits to v1.41 for all of 1.x. Point a Docker client at it **for
that client only**:

```bash
DOCKER_HOST=unix://$HOME/.cocker/docker.sock docker ps
```

> **Exporting `DOCKER_HOST` in your shell breaks the `cocker` CLI.** cocker
> reads `DOCKER_HOST` too, and sends its own protocol to the Docker socket:
> `cocker ps` prints nothing and `cocker version` hangs. If you export it,
> also export `COCKER_HOST=unix://$HOME/.cocker/cocker.sock`, which cocker
> reads first.

**VS Code Dev Containers.** Launch the editor from a shell where both variables
are set, then *Reopen in Container*.

**JetBrains.** *Settings → Build, Execution, Deployment → Docker → + → Unix
socket*, path `~/.cocker/docker.sock`.

An endpoint cocker does not implement answers **`501`**, so a gap shows up as a
clear error rather than a wrong result.

| feature | cocker | notes |
|---|---|---|
| run, ps, stop, rm, logs, exec, cp, stats, top | ✅ | |
| build, multi-stage | ✅ | `ARG` before `FROM`, `COPY --from`, `HEALTHCHECK`, `USER` |
| pull and push | ✅ | OCI v2, private registries with `cocker login` |
| compose | ✅ | profiles, override files, networks, volumes, `depends_on` conditions, healthchecks |
| TTY (`-it`), `attach`, resize | ✅ | real PTY, exit code passed through |
| `--privileged`, `--cap-add`, `--cap-drop` | ✅ | applied before `USER` drops privileges, for `exec` too |
| `--read-only`, `--tmpfs`, `--add-host`, `--dns` | ✅ | |
| TCP and UDP port publishing | ✅ | `127.0.0.1:` binds stay local |
| restart policies | ✅ | `always` and `unless-stopped` come back after a daemon restart |
| healthchecks | ✅ | Dockerfile, CLI flags, compose; `State.Health` over the API |
| `buildx` multi-arch | ⚠️ | the command exists; cross-arch builds are not end-to-end tested |
| `swarm`, `stack`, `service`, `node` | 🟡 | single node only, built on compose |
| `secret`, `config` | 🟡 | stored on the Mac; not mounted into containers |
| `plugin` | 🟡 | recorded so compose files parse; never executed |
| cgroup limits inside the VM | ❌ | the VM's CPUs and memory are the limit |
| overlay and macvlan drivers | ❌ | bridge networks only |
| logging drivers | ❌ | in-memory ring buffer only |

### Relationship with `apple/container`

They do different jobs, and cocker needs it: cocker boots the Linux kernel that
`apple/container` ships.

| | |
|---|---|
| `container machine` | a persistent dev VM you ssh into and keep |
| cocker | Docker workflows: `run`, `compose`, an Engine API socket |

---

## iCloud Drive projects

cocker detects a project under iCloud Drive on its own: under
`~/Library/Mobile Documents/com~apple~CloudDocs/`, or any path carrying a
`com.apple.fileprovider.*` attribute, which covers synced Desktop and
Documents. There is no flag to set.

**The problem.** `bird`, the iCloud Drive daemon, downloads a missing file when
something reads it. Under the many parallel reads of a build it often answers
`EDEADLK`, and `COPY` stalls or fails with no useful message.

**What cocker does** on `cocker build` and `cocker compose up`:

1. downloads the missing files first, with progress, through Apple's
   `startDownloadingUbiquitousItem` — skipped when everything is local;
2. copies the project with `rsync` to
   `~/Library/Caches/cocker/staging/<name>-<hash>/`, away from `bird`;
3. applies `.dockerignore` and `.cockerignore`, plus `.git`, `node_modules`,
   `.DS_Store` and `*.icloud`;
4. reuses that copy next time, so only changed files are read again.

```bash
cocker icloud status [path] [--json]   # downloaded, missing, downloading
cocker icloud prefetch [path]          # download everything now
cocker icloud cache-clear              # delete the staging copies
```

---

## Remote access over TLS

cockerd can also serve the Docker API on TCP, with mutual TLS.

```bash
cocker daemon tls-init                           # once: writes ~/.cocker/tls/
COCKER_TCP_TLS_PORT=2376 cocker daemon start     # also listens on tcp :2376
```

On the client, set `DOCKER_HOST=tcp://<host>:2376`, `DOCKER_TLS_VERIFY=1`, and
`DOCKER_CERT_PATH` to a copy of `~/.cocker/tls`. The Unix sockets keep working.

Three choices that look arbitrary, and are forced by macOS:

| choice | why |
|---|---|
| ECDSA P-256 keys, not RSA | macOS imports the key into its legacy CSSM keychain, which cannot make the RSA-PSS signature TLS 1.3 needs. ECDSA signs the same way in TLS 1.2 and 1.3. |
| the key is warmed up at start | the first signature with a fresh key takes 9–12 s, minutes on a cold keychain. `daemon start` pays it once, before the port opens. |
| client certificates required | trust is pinned to the CA from `tls-init`. `COCKER_TCP_TLS_NO_CLIENT_AUTH=1` accepts clients without one. |

---

## MCP server

`cocker-mcp` lets an MCP client — Claude Desktop, Claude Code, your own agent —
drive cocker. It speaks the [Model Context Protocol](https://modelcontextprotocol.io/)
on stdin and stdout, and exposes 29 tools over containers, images, volumes,
networks, compose and the system.

In `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "cocker": { "command": "/opt/homebrew/bin/cocker-mcp" }
  }
}
```

---

## Shell completion

```bash
cocker shell-completion zsh  > /usr/local/share/zsh/site-functions/_cocker
cocker shell-completion bash > /usr/local/etc/bash_completion.d/cocker
cocker shell-completion fish > ~/.config/fish/completions/cocker.fish
cocker autocomplete install   # popup spec for Kiro CLI / Fig
```

---

## Environment variables

| variable | effect |
|---|---|
| `COCKER_ROOT` | data directory (default `~/.cocker`) |
| `COCKER_HOST` | daemon socket for the CLI, as `unix://…`; read before `DOCKER_HOST` |
| `COCKER_SOCKET` | IPC socket path |
| `COCKER_LOG_LEVEL` | `debug`, `info` (default), `warn`, `error` |
| `COCKER_LOG_FORMAT` | `text` (default) or `json` |
| `COCKER_TRACE` | `stderr` to emit OTLP-compatible JSON spans |
| `COCKER_DNS_PORT` | internal DNS port (default `5300`) |
| `COCKER_STATIC_ETH0` | `0` goes back to DHCP for `eth0` |
| `COCKER_GC_DAYS` | remove unused images older than this many days (default `30`; `0` disables) |
| `COCKER_TCP_TLS_PORT` | open the TLS Docker API on this TCP port |
| `COCKER_TCP_TLS_NO_CLIENT_AUTH` | `1` accepts TLS clients without a certificate |
| `COCKER_FORCE_STAGE` | `1` stages every build context, iCloud or not |
| `COCKER_ICLOUD_TIMEOUT` | timeout for iCloud queries, in seconds (default `30`) |

---

## Project layout

```
Sources/
  CockerCore/      shared types, IPC protocol, OCI client, Dockerfile parser
  CockerCLI/       the cocker command (swift-argument-parser)
  CockerDaemon/    cockerd: engine, VM runtime, compose, DNS, L2 switch, Docker API
  CockerPortFwd/   cocker-portfwd, the per-port relay
  CockerMCP/       cocker-mcp, the MCP server
cocker-init/       PID 1 inside each VM, in C, cross-built with zig
Tests/             unit tests, and Tests/e2e/ for real containers
Formula/           the Homebrew formula
docs/              roadmap, UX charter, man pages, diagrams
```

Every command's look — icons, colours, errors, tables — follows
[`docs/UX-CHARTER.md`](docs/UX-CHARTER.md).

The diagrams are written in [D2](https://d2lang.com) in
[`docs/diagrams/`](docs/diagrams/) and rendered twice, dark and light, by
`docs/diagrams/render.py`. All their text sits at a contrast of 7:1 or more.

---

## Testing

```bash
swift test                 # unit tests
Tests/e2e/run-all.sh       # end-to-end; needs a running cockerd
```

**GitHub's hosted macOS runners cannot boot a VM.** They are VMs themselves,
and a VM inside a VM needs an M3 or later. So CI splits in two:

| job | runs on | covers |
|---|---|---|
| Swift tests | GitHub-hosted | unit tests, with a 90 % line-coverage gate |
| build + package | GitHub-hosted | compiling, cross-building `cocker-init`, packing the initrd, the signed entitlement |
| e2e (self-hosted, real VMs) | a self-hosted Apple Silicon Mac | the whole `Tests/e2e` suite on real containers |

The e2e job targets the labels `self-hosted, macOS, ARM64, vm-capable`. It
refuses to run on a machine that is itself virtualised, and on pull requests
from forks. The repository also requires approval before it runs workflows for
outside contributors.

---

## More

| file | contents |
|---|---|
| [`CHANGELOG.md`](CHANGELOG.md) | what changed, release by release |
| [`docs/ROADMAP-1.0.md`](docs/ROADMAP-1.0.md) | what 1.0 means, in full |
| [`docs/UX-CHARTER.md`](docs/UX-CHARTER.md) | how every command looks |
| [`SECURITY.md`](SECURITY.md) | reporting a vulnerability |

---

MIT — see [LICENSE](LICENSE). Made by **Gloire Bikouta**.
