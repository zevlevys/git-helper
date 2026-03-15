## AI Commit Helper

This repository provides a small CLI tool that helps an AI system step through a queue of patch files, reviewing and applying them as real git commits.

The directory layout is expected to look like this:

- `.`: tool root (this repo)
- `./<your-repo>`: the git repository the patches should be applied to
- `./<your-patches-dir>`: directory containing patch files (typically generated via `git format-patch`)

The tool maintains its own state in `.ai-commit-state.json` in the tool root.

### Installation

- **Python**: Requires Python 3.8+.
- **Git**: The `git` command must be available in `PATH`.

### Patch format

Patches should be standard `git format-patch` output, so that `git am` can consume them and recreate commits with the original author, date, and commit message.

Example of generating patches from a repo:

```bash
git format-patch <base-ref>..HEAD -o /path/to/patches
```

### Commands

All commands are run from the tool root (this repo) unless you override `--root`.

- **Reset**: capture or reuse the original baseline of the target repo, reset it, and rebuild the patch queue.

```bash
python ai_commit_tool.py reset --repo ../target-repo --patches ../patches
```

Behavior:

- On first run, records the current `HEAD` of `--repo` as the "original" baseline.
- On subsequent runs, reuses that baseline.
- Runs `git reset --hard <original_ref>` and `git clean -fdx` in the repo.
- Scans the patches directory for `*.patch` / `*.mbox` files and sorts them by name.
- Writes tool state to `.ai-commit-state.json`.

- **Next commit**: stage the next patch for review by copying it into the repo.

```bash
python ai_commit_tool.py next-commit
```

Behavior:

- Copies the next patch (or the first, after reset) to **`<repo>/next-commit.patch`**.
- Outputs JSON with only the path to that file: `{"path": "/absolute/path/to/repo/next-commit.patch"}`.
- If already reviewing, re-outputs the same path so the AI can re-fetch it.
- If there are no patches or the queue is done: `{"status": "done", "reason": "no_patches"}` or `{"status": "done"}`.

- **Accept**: apply the current patch as a commit. The AI must then call **next-commit** to get the next patch.

```bash
python ai_commit_tool.py accept
```

Behavior:

- Applies the file at `<repo>/next-commit.patch` with `git am` (preserving message, author, date).
- Removes `next-commit.patch` from the repo.
- If there are more patches: outputs `{"status": "ok"}` and leaves state ready for **next-commit**.
- If there are no more patches: outputs `{"status": "done"}`.

The AI only ever receives a path (to `next-commit.patch`) from **next-commit**, or a status from **accept**; no indices or extra metadata.

### Example workflow

1. Reset and get the first patch:

   ```bash
   python ai_commit_tool.py reset --repo ../target-repo --patches ../patches
   python ai_commit_tool.py next-commit
   # -> {"path": "/abs/path/to/target-repo/next-commit.patch"}
   ```

2. The AI reads and reviews `target-repo/next-commit.patch`.

3. If the AI accepts the commit:

   ```bash
   python ai_commit_tool.py accept
   # -> applies it; {"status": "ok"} if more patches, {"status": "done"} if none left
   ```

4. If there are more patches, the AI requests the next one and repeats:

   ```bash
   python ai_commit_tool.py next-commit
   # -> {"path": "/abs/path/to/target-repo/next-commit.patch"} (next patch copied there)
   ```

   Then review → accept → next-commit → … until `accept` returns `{"status": "done"}`.

To start over from the original repo state and the beginning of the patch queue, run `reset` again.

