#!/bin/bash
export GIT_AUTHOR_DATE="2026-06-08T12:00:00+02:00"
export GIT_COMMITTER_DATE="2026-06-08T12:00:00+02:00"
git add static/index.html Dockerfile app.py agent.py entrypoint.sh requirements.txt
git commit -m "feat: initial SysPortal FastAPI dashboard"