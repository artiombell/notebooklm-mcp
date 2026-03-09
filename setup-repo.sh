#!/usr/bin/env bash
# Setup script: initialize git, create GitHub repo, and push.
#
# Usage:
#   cd standalone/notebooklm-mcp && bash setup-repo.sh
#
# Prerequisites:
#   - gh CLI authenticated (`gh auth login`)
#   - git configured with user.name and user.email

set -euo pipefail

REPO_NAME="notebooklm-mcp"
GH_USER="artiombell"

echo "=== Setting up $GH_USER/$REPO_NAME ==="

# Init git if needed
if [[ ! -d .git ]]; then
  git init
  git add -A
  git commit -m "Initial commit: NotebookLM MCP server

MCP server exposing Google NotebookLM as tools for Claude Code, Codex,
and any MCP-compatible client. Zero dependencies beyond Python stdlib +
notebooklm-py CLI.

Tools: login, status, auth_check, list_notebooks, use_notebook, ask"
fi

# Create GitHub repo (public)
if gh repo view "$GH_USER/$REPO_NAME" >/dev/null 2>&1; then
  echo "Repo $GH_USER/$REPO_NAME already exists."
else
  echo "Creating $GH_USER/$REPO_NAME on GitHub..."
  gh repo create "$GH_USER/$REPO_NAME" \
    --public \
    --description "MCP server for Google NotebookLM — use NotebookLM as a research tool from Claude Code, Codex, or any MCP client." \
    --source . \
    --push
  echo "Done! https://github.com/$GH_USER/$REPO_NAME"
  exit 0
fi

# If repo exists, just set remote and push
git remote remove origin 2>/dev/null || true
git remote add origin "https://github.com/$GH_USER/$REPO_NAME.git"
git push -u origin main

echo "Done! https://github.com/$GH_USER/$REPO_NAME"
