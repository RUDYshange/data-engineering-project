#!/usr/bin/env python3
"""Export the project's GitLab issues/tasks and move finished ones to 'done'.

Standard library only. Token: GitLab > Preferences > Access tokens, scope
`api`. Set it in your terminal; never paste it in chat or commit it:
    export GITLAB_TOKEN=...

  # 1. export everything to issues_export.json and print a compact table
  python3 scripts/gitlab_board_tool.py export --url https://gitlab.wethinkco.de \
      --project boracjhb025/data-engineering-project-2024-group-11

  # 2. dry run: show what would move (nothing changes without --apply)
  python3 scripts/gitlab_board_tool.py move --url ... --project ... --iids 12,13,14

  # 3. really move them (sets label `done`, removes the other status labels)
  python3 scripts/gitlab_board_tool.py move --url ... --project ... --iids 12,13,14 --apply
  # add --close to also close them; --title-prefix "[Day 6]" selects by title
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

STATUS = ["backlog", "ready_for_dev", "in_dev", "in_testing",
          "ready_for_showcase", "done"]


def call(base, token, method, path, params=None, body=None):
    url = f"{base.rstrip('/')}/api/v4{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("PRIVATE-TOKEN", token)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode()
            return (json.loads(raw) if raw else None), r.headers
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {path} -> HTTP {e.code}: "
                         f"{e.read().decode()[:300]}")
    except urllib.error.URLError as e:
        raise SystemExit(f"{method} {path} -> {e.reason}")


def fetch_all(base, token, pid, extra=None):
    items, page = [], "1"
    while page:
        params = {"per_page": 100, "page": page, "state": "all"}
        params.update(extra or {})
        data, headers = call(base, token, "GET",
                             f"/projects/{pid}/issues", params)
        items.extend(data or [])
        page = headers.get("X-Next-Page") or ""
    return items


def load(base, token, project):
    pid = urllib.parse.quote(project, safe="")
    seen, out = set(), []
    # tasks (child items) may need an explicit issue_type on newer GitLab
    for kind in (None, "task", "incident"):
        try:
            extra = {"issue_type": kind} if kind else None
            for i in fetch_all(base, token, pid, extra):
                if i["iid"] not in seen:
                    seen.add(i["iid"])
                    out.append(i)
        except SystemExit as exc:
            if kind is None:
                raise
            print(f"(skipped issue_type={kind}: {exc})", file=sys.stderr)
    return pid, sorted(out, key=lambda i: i["iid"])


def status_of(issue):
    for lab in issue.get("labels", []):
        if lab in STATUS:
            return lab
    return "-"


def cmd_export(args, token):
    _pid, issues = load(args.url, token, args.project)
    slim = [{
        "iid": i["iid"], "type": i.get("issue_type") or i.get("type"),
        "state": i["state"], "status": status_of(i),
        "labels": i.get("labels", []),
        "assignees": [a["username"] for a in i.get("assignees", [])],
        "milestone": (i.get("milestone") or {}).get("title"),
        "due": i.get("due_date"), "title": i["title"], "url": i["web_url"],
    } for i in issues]
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(slim, fh, indent=2)
    print(f"{len(slim)} items -> {args.out}\n")
    print("iid | state  | status             | owner      | title")
    for s in slim:
        print(f"{s['iid']:>3} | {s['state']:<6} | {s['status']:<18} | "
              f"{','.join(s['assignees'])[:10]:<10} | {s['title'][:90]}")


def cmd_move(args, token):
    pid, issues = load(args.url, token, args.project)
    wanted = {int(x) for x in args.iids.split(",") if x.strip()} \
        if args.iids else set()
    chosen = [i for i in issues
              if i["iid"] in wanted
              or any(i["title"].startswith(p) for p in args.title_prefix)]
    if not chosen:
        raise SystemExit("Nothing selected: use --iids and/or --title-prefix")
    for i in chosen:
        print(f"#{i['iid']} {i['title'][:80]}  [{status_of(i)} -> done]"
              f"{' + close' if args.close else ''}")
        if not args.apply:
            continue
        remove = [s for s in STATUS if s != "done" and s in i["labels"]]
        body = {"add_labels": "done"}
        if remove:
            body["remove_labels"] = ",".join(remove)
        if args.close:
            body["state_event"] = "close"
        call(args.url, token, "PUT", f"/projects/{pid}/issues/{i['iid']}",
             body=body)
    print("\nDone." if args.apply else "\nDry run: add --apply to change.")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawTextHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("export", "move"):
        s = sub.add_parser(name)
        s.add_argument("--url", required=True)
        s.add_argument("--project", required=True)
        if name == "export":
            s.add_argument("--out", default="issues_export.json")
        else:
            s.add_argument("--iids", default="")
            s.add_argument("--title-prefix", action="append", default=[])
            s.add_argument("--close", action="store_true")
            s.add_argument("--apply", action="store_true")
    args = p.parse_args()
    token = os.environ.get("GITLAB_TOKEN")
    if not token:
        raise SystemExit("Set GITLAB_TOKEN first (never paste it in chat).")
    {"export": cmd_export, "move": cmd_move}[args.cmd](args, token)


if __name__ == "__main__":
    main()
