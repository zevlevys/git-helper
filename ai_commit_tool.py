#!/usr/bin/env python3
import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, asdict
from typing import List, Optional


NEXT_COMMIT_PATCH = "next-commit.patch"


STATE_FILENAME = ".ai-commit-state.json"


@dataclass
class ToolState:
    repo_dir: str
    patches_dir: str
    patches: List[str]
    current_index: int
    mode: str  # "idle" | "reviewing" | "done"
    original_ref: Optional[str]


def run_git(repo_dir: str, args: List[str]) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["git"] + args,
        cwd=repo_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed with code {result.returncode}:\n"
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )
    return result


def load_state(root: str) -> Optional[ToolState]:
    path = os.path.join(root, STATE_FILENAME)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return ToolState(
        repo_dir=data["repo_dir"],
        patches_dir=data["patches_dir"],
        patches=data["patches"],
        current_index=data["current_index"],
        mode=data["mode"],
        original_ref=data.get("original_ref"),
    )


def save_state(root: str, state: ToolState) -> None:
    path = os.path.join(root, STATE_FILENAME)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(asdict(state), f, indent=2)


def discover_patches(patches_dir: str) -> List[str]:
    if not os.path.isdir(patches_dir):
        raise SystemExit(f"Patches directory not found: {patches_dir}")
    entries = [
        f
        for f in os.listdir(patches_dir)
        if os.path.isfile(os.path.join(patches_dir, f))
        and f.lower().endswith((".patch", ".mbox"))
    ]
    entries.sort()
    return entries


def ensure_repo(repo_dir: str) -> None:
    if not os.path.isdir(repo_dir):
        raise SystemExit(f"Repo directory not found: {repo_dir}")
    git_dir = os.path.join(repo_dir, ".git")
    if not os.path.isdir(git_dir):
        raise SystemExit(f"Directory is not a git repo: {repo_dir}")


def next_commit_patch_path(repo_dir: str) -> str:
    return os.path.abspath(os.path.join(repo_dir, NEXT_COMMIT_PATCH))


def copy_current_patch_to_repo(state: ToolState) -> str:
    """Copy the patch at state.current_index to repo_dir/next-commit.patch. Return its absolute path."""
    path = os.path.join(state.patches_dir, state.patches[state.current_index])
    dest = os.path.join(state.repo_dir, NEXT_COMMIT_PATCH)
    shutil.copy2(path, dest)
    return next_commit_patch_path(state.repo_dir)


def cmd_reset(args: argparse.Namespace) -> None:
    root = os.path.abspath(args.root)
    repo_dir = os.path.abspath(args.repo)
    patches_dir = os.path.abspath(args.patches)

    ensure_repo(repo_dir)
    patches = discover_patches(patches_dir)

    # Determine original_ref. If we have a previous state with original_ref, keep it.
    prev_state = load_state(root)
    if prev_state and prev_state.original_ref:
        original_ref = prev_state.original_ref
    else:
        # Capture current HEAD as the "original" baseline.
        cp = run_git(repo_dir, ["rev-parse", "HEAD"])
        original_ref = cp.stdout.strip()

    # Reset repo to original_ref and clean.
    run_git(repo_dir, ["reset", "--hard", original_ref])
    run_git(repo_dir, ["clean", "-fdx"])

    state = ToolState(
        repo_dir=repo_dir,
        patches_dir=patches_dir,
        patches=patches,
        current_index=0,
        mode="idle",
        original_ref=original_ref,
    )
    save_state(root, state)

    print(
        json.dumps(
            {
                "status": "ok",
                "action": "reset",
                "original_ref": original_ref,
                "patch_count": len(patches),
            }
        )
    )


def cmd_next_commit(args: argparse.Namespace) -> None:
    root = os.path.abspath(args.root)
    state = load_state(root)
    if not state:
        raise SystemExit(
            "No state file found. Run `reset` first with --repo and --patches."
        )

    ensure_repo(state.repo_dir)

    if not state.patches:
        print(json.dumps({"status": "done", "reason": "no_patches"}))
        return

    if state.mode == "idle":
        state.mode = "reviewing"
        path = copy_current_patch_to_repo(state)
        save_state(root, state)
        print(json.dumps({"path": path}))
        return

    if state.mode == "reviewing":
        path = next_commit_patch_path(state.repo_dir)
        if os.path.isfile(path):
            print(json.dumps({"path": path}))
        else:
            raise SystemExit("next-commit.patch missing in repo; run reset and next-commit again.")
        return

    if state.mode == "done":
        print(json.dumps({"status": "done"}))
        return

    raise SystemExit(f"Unknown mode in state: {state.mode}")


def cmd_accept(args: argparse.Namespace) -> None:
    root = os.path.abspath(args.root)
    state = load_state(root)
    if not state:
        raise SystemExit(
            "No state file found. Run `reset` first with --repo and --patches."
        )

    ensure_repo(state.repo_dir)

    if state.mode != "reviewing" or state.current_index >= len(state.patches):
        raise SystemExit("No commit under review. Run next-commit first.")

    patch_file = os.path.join(state.repo_dir, NEXT_COMMIT_PATCH)
    if not os.path.isfile(patch_file):
        raise SystemExit("next-commit.patch not found in repo; run next-commit first.")

    run_git(state.repo_dir, ["am", patch_file])
    state.current_index += 1
    try:
        os.remove(patch_file)
    except OSError:
        pass

    if state.current_index >= len(state.patches):
        state.mode = "done"
        save_state(root, state)
        print(json.dumps({"status": "done"}))
        return

    state.mode = "idle"
    save_state(root, state)
    print(json.dumps({"status": "ok"}))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "AI commit helper: manage review/apply cycle for a queue of patch files."
        )
    )
    parser.add_argument(
        "--root",
        default=".",
        help="Root directory where the tool and state file live (default: current directory).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    reset_p = subparsers.add_parser(
        "reset",
        help="Reset the repo to its original state and rebuild the patch queue.",
    )
    reset_p.add_argument(
        "--repo",
        required=True,
        help="Path to the git repository to operate on.",
    )
    reset_p.add_argument(
        "--patches",
        required=True,
        help="Path to directory containing patch files.",
    )
    reset_p.set_defaults(func=cmd_reset)

    next_p = subparsers.add_parser(
        "next-commit",
        help="Copy the next patch to repo/next-commit.patch and output its path.",
    )
    next_p.set_defaults(func=cmd_next_commit)

    accept_p = subparsers.add_parser(
        "accept",
        help="Apply the current next-commit.patch as a commit. Call next-commit to get the next patch.",
    )
    accept_p.set_defaults(func=cmd_accept)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except RuntimeError as e:
        print(json.dumps({"status": "error", "error": str(e)}), file=sys.stderr)
        return 1
    except SystemExit as e:
        # Allow SystemExit from our own checks to surface as non-zero exit.
        if e.code:
            return int(e.code)
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

