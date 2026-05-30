# MZ1312 Orchestrator

> Top-level orchestration agent for the MZ1312 ecosystem.
> Coordinates Drifter, Oracle, Unorthodoxed, and Sentient Core
> across local machines and remote nodes.

## Architecture

```
┌─────────────────────────────────────────────┐
│  orchestrator.py · intent router            │
├──────────────┬──────────────────────────────┤
│ skills/      │ deploy · review · research · debug
├──────────────┼──────────────────────────────┤
│ tools/       │ bash · ssh · mqtt · git · workflow
├──────────────┴──────────────────────────────┤
│ config.yaml · nodes · repos · workflows     │
└─────────────────────────────────────────────┘
```

- **Skills** are domain tasks. Each declares trigger keywords; the router
  matches them against the free-form intent.
- **Tools** are side-effecting capabilities. Skills compose them.
- **Workflows** are declarative step lists in `config.yaml` for repeatable
  cron-style jobs.
- **Context** flows through every call carrying the loaded config, cwd,
  and an append-only audit log.

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/thotsl4yer69/mz1312-orchestrator/main/install.sh | bash
```

Or, locally:

```bash
git clone https://github.com/thotsl4yer69/mz1312-orchestrator
cd mz1312-orchestrator
./install.sh
```

Add `--systemd` to register a unit that keeps the orchestrator REPL alive.

## Configure

Edit `~/.mz1312/config.yaml`. Key sections:

| Section     | What it holds                                              |
| ----------- | ---------------------------------------------------------- |
| `nodes`     | SSH-addressable remote machines (host, user, key, restart) |
| `repos`     | Local and remote paths of each ecosystem repo              |
| `services`  | Systemd services the debug skill knows how to inspect      |
| `workflows` | Named multi-step jobs runnable via `mz1312 task <name>`    |

## Use

```bash
# free-form intent — router picks the skill
mz1312 run "deploy drifter to garage-pi"
mz1312 run "review oracle"
mz1312 run "why is drifter logs failing on garage-pi"
mz1312 run "research mqtt topic naming"

# named workflow
mz1312 task build-and-deploy-drifter
mz1312 task health-check-fleet

# interactive REPL
mz1312 shell

# inventory
mz1312 status
```

## Skills

| Skill      | Triggers                                                | Composes                |
| ---------- | ------------------------------------------------------- | ----------------------- |
| `deploy`   | deploy, ship, release, push, restart, rollout           | git → ssh → ssh → mqtt  |
| `review`   | review, audit, lint, check, test, verify                | bash (lang-aware)       |
| `research` | research, find, search, lookup, how does, where is      | bash (git-log) + docs   |
| `debug`    | debug, logs, why is, broken, failing, error, down       | ssh + bash + diagnosis  |

## Tools

| Tool       | Purpose                                          |
| ---------- | ------------------------------------------------ |
| `bash`     | Local shell with capture + timeout               |
| `ssh`      | Remote command exec (paramiko or `ssh` fallback) |
| `mqtt`     | Publish + request/reply (paho-mqtt)              |
| `git`      | status, pull, commit_push, checkout              |
| `workflow` | Run a declarative step list, sequential or parallel |

## Add a skill

1. Drop `skills/<name>.py` exposing `SKILL = <Class>()`.
2. Class needs `name`, `description`, `triggers`, and `async run(intent, ctx, tools)`.
3. Restart the orchestrator — the registry reloads on boot.

## Add a tool

Same shape under `tools/<name>.py`, exposing `TOOL`. Tools should be
small, side-effecting, and return a `{"ok": bool, ...}` dict.

## Workflow syntax

```yaml
workflows:
  my-job:
    parallel: false           # set true to run all steps concurrently
    steps:
      - tool: bash
        args:
          command: echo hi
          cwd: /tmp
        continue_on_error: false
      - tool: ssh
        args:
          node: garage-pi
          command: uptime
```

## Audit log

Every dispatch records into `Context.audit`. To persist, wire your own
sink — e.g., append to JSONL in a `mqtt.run` step at the end of a workflow.

## License

MIT © MZ1312
