#!/usr/bin/env python3
"""Create the WTC capstone board on GitLab, laid out like your old project:

  * a label-column board (backlog > ready_for_dev > in_dev > in_testing >
    ready_for_showcase > done, plus GitLab's own Open and Closed columns)
  * "Story" issues as parents (D1-D7, engineering standards, final demo plan)
    with the plan's day tasks attached as CHILD ITEMS (GitLab Tasks)
  * the gates, decisions, rules, risks and resilience matrix as normal issues
  * assignee, labels, milestone, start and due dates on everything

It reuses the plan data in create_issues_full_plan.py, which must sit in the
same folder as this file. Dry run by default: nothing is created without --apply.
Needs only Python 3 (standard library).

Token: GitLab > your avatar > Preferences > Access tokens > create a personal
access token with the `api` scope, then in your terminal (never paste it in chat
or commit it):
    export GITLAB_TOKEN=...            (Windows PowerShell: $env:GITLAB_TOKEN="...")

Examples
  python3 create_gitlab_issues.py --url https://gitlab.example.com --project group/repo
  python3 create_gitlab_issues.py --url https://gitlab.example.com --project group/repo \
      --apply --only D1                       # try ONE story and its tasks first
  python3 create_gitlab_issues.py --url https://gitlab.example.com --project group/repo \
      --apply --assign M1=alice,M2=bob,M3=carol,M4=dave
Safe to re-run: labels, milestones, the board and issues that already exist are skipped.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    import create_issues_full_plan as plan
except ImportError:
    sys.exit("Put create_issues_full_plan.py in the same folder as this script.")

# board columns, in order: (label, colour)
STATUS = [("backlog", "#dc2626"), ("ready_for_dev", "#16a34a"), ("in_dev", "#f59e0b"),
          ("in_testing", "#3b82f6"), ("ready_for_showcase", "#eab308"), ("done", "#6b8f71")]

GQL_UPDATE = ("mutation($input: WorkItemUpdateInput!) "
              "{ workItemUpdate(input: $input) { errors workItem { id } } }")


class ApiError(Exception):
    pass


class GitLab:
    def __init__(self, base, token, project):
        self.base = base.rstrip("/")
        self.token = token
        self.pid = urllib.parse.quote(project, safe="")
        # newer GitLab uses WorkItem ids; older accepts Issue ids. The first that works is kept.
        self.gid_styles = ["gid://gitlab/WorkItem/{}", "gid://gitlab/Issue/{}"]

    def _req(self, method, url, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("PRIVATE-TOKEN", self.token)
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode()
                return (json.loads(raw) if raw else None), r.headers
        except urllib.error.HTTPError as e:
            raise ApiError(f"{method} {url} -> HTTP {e.code}: {e.read().decode()[:400]}")
        except urllib.error.URLError as e:
            raise ApiError(f"{method} {url} -> {e.reason}")

    def rest(self, method, path, body=None, params=None):
        url = f"{self.base}/api/v4{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        return self._req(method, url, body)[0]

    def pages(self, path, params=None):
        out, page = [], 1
        while True:
            q = urllib.parse.urlencode(dict(params or {}, per_page=100, page=page))
            data, headers = self._req("GET", f"{self.base}/api/v4{path}?{q}")
            out += data or []
            nxt = headers.get("X-Next-Page")
            if not nxt:
                return out
            page = int(nxt)

    def _wi_update(self, build):
        for style in list(self.gid_styles):
            try:
                res = self._req("POST", f"{self.base}/api/graphql",
                                {"query": GQL_UPDATE, "variables": {"input": build(style)}})[0]
            except ApiError:
                continue
            node = ((res.get("data") or {}).get("workItemUpdate")) or {}
            if not res.get("errors") and not node.get("errors"):
                self.gid_styles = [style] + [s for s in self.gid_styles if s != style]
                return True
        return False

    def link_parent(self, child_id, parent_id):
        return self._wi_update(lambda s: {"id": s.format(child_id),
                                          "hierarchyWidget": {"parentId": s.format(parent_id)}})

    def set_dates(self, item_id, start, due):
        return self._wi_update(lambda s: {"id": s.format(item_id),
                                          "startAndDueDateWidget": {"startDate": start, "dueDate": due}})


def parent_key(cell):
    for a in cell["areas"]:
        if re.fullmatch(r"D[1-7]", a):
            return a
    return "DEMO" if "demo" in cell["areas"] else "INFRA"


def parse_assignees(text):
    out = {}
    for part in filter(None, (text or "").split(",")):
        k, _, v = part.partition("=")
        if k and v:
            out[k.strip().upper()] = v.strip()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True, help="your GitLab address, e.g. https://gitlab.com")
    ap.add_argument("--project", required=True, help="group/project path or numeric project id")
    ap.add_argument("--apply", action="store_true", help="actually create things (default: dry run)")
    ap.add_argument("--calendar", choices=["compressed", "plan"], default="compressed")
    ap.add_argument("--assign", default="", help="e.g. M1=alice,M2=bob,M3=carol,M4=dave (GitLab usernames)")
    ap.add_argument("--board-name", default="Development")
    ap.add_argument("--only", metavar="KEY", help="D1..D7, INFRA or DEMO: create just that story and its tasks")
    ap.add_argument("--flat", action="store_true", help="no child items: create the day tasks as normal issues")
    args = ap.parse_args()

    cal = plan.calendar(args.calendar)
    ms = plan.milestones(cal)
    by_label = {plan.label(d): d for d in cal.values()}

    def when(i):
        t = i["target"]
        return by_label[t[3:] if t.startswith("by ") else t]

    # ---- sort the plan's issues into stories (parents), tasks (children) and plain issues
    stories, cells, tops = {}, [], []
    for i in plan.make_issues(cal, ms):
        t = i["title"]
        i["gl_title"] = t
        if t.startswith("[Day "):
            cells.append(i)
        elif i["kind"] == "epic":
            key = next(a for a in i["areas"] if re.fullmatch(r"D[1-7]", a))
            i["gl_title"] = f"Story: {t.split('Deliverable checklist: ', 1)[1]} ({key})"
            stories[key] = i
        elif t.startswith("[ALL] Engineering standards"):
            stories["INFRA"] = i
        elif t.startswith("[M4] Final demo plan"):
            stories["DEMO"] = i
        else:
            tops.append(i)
    children = {k: [] for k in stories}
    for c in cells:
        children[parent_key(c)].append(c)
    if args.only:
        if args.only not in stories:
            sys.exit(f"--only must be one of: {', '.join(stories)}")
        stories = {args.only: stories[args.only]}
        children = {args.only: children[args.only]}
        tops = []

    def span(story_key):
        ds = [when(c) for c in children[story_key]] or [when(stories[story_key])]
        return min(ds), max(ds)

    def status_for(i, story_key=None):
        day1 = i["title"].startswith("[Day 1]") or (
            story_key is not None and any(c["title"].startswith("[Day 1]") for c in children[story_key]))
        return "ready_for_dev" if day1 else "backlog"

    def labels_for(i, status):
        return ["story" if lab == "epic" else lab for lab in plan.issue_labels(i)] + [status]

    # ------------------------------------------------------------------ dry run
    if not args.apply:
        print(f"DRY RUN for {args.url} / {args.project} (calendar: {args.calendar}). "
              f"Nothing will be created; add --apply.\n")
        print("Board '%s': Open | %s | Closed\n" % (args.board_name, " | ".join(s for s, _ in STATUS)))
        for key, s in stories.items():
            lo, hi = span(key)
            print(f"{s['gl_title']}   [{status_for(s, key)}]  {plan.label(lo)} -> {plan.label(hi)}")
            for c in children[key]:
                print(f"    - {c['title']}   ({c['target']})")
        for t in tops:
            print(f"{t['gl_title']}   [{status_for(t)}]  {t['target']}")
        n_tasks = sum(len(v) for v in children.values())
        print(f"\n{len(stories)} stories with {n_tasks} child tasks, {len(tops)} plain issues, "
              f"{len(ms)} milestones, board with {len(STATUS)} label columns")
        return

    token = os.environ.get("GITLAB_TOKEN")
    if not token:
        sys.exit("Set GITLAB_TOKEN first (personal access token with the api scope).")
    gl = GitLab(args.url, token, args.project)
    pid = gl.pid
    assignees = parse_assignees(args.assign)

    try:
        # assignees
        user_ids = {}
        for member, username in assignees.items():
            found = gl.rest("GET", "/users", params={"username": username})
            if not found:
                sys.exit(f"GitLab user '{username}' not found")
            user_ids[member] = found[0]["id"]

        # labels
        existing = {l["name"]: l for l in gl.pages(f"/projects/{pid}/labels")}
        wanted = [(n, "#" + c, d) for n, (c, d) in plan.LABELS.items() if n != "epic"]
        wanted.append(("story", "#8b5cf6", "Story: parent issue with child tasks"))
        wanted += [(n, c, "Board column") for n, c in STATUS]
        for name, color, desc in wanted:
            if name not in existing:
                existing[name] = gl.rest("POST", f"/projects/{pid}/labels",
                                         {"name": name, "color": color, "description": desc})
        print(f"labels ready ({len(wanted)})")

        # milestones
        mile = {m["title"]: m for m in gl.pages(f"/projects/{pid}/milestones")}
        starts = {"G1": cal[1], "G2": cal[6], "G3": cal[11], "DEMO": cal[14]}
        for key, (title, due, desc) in ms.items():
            if title not in mile:
                mile[title] = gl.rest("POST", f"/projects/{pid}/milestones", {
                    "title": title, "description": desc,
                    "start_date": starts[key].isoformat(), "due_date": due.isoformat()})
                print(f"milestone created: {title}")

        # board with one list per status label
        boards = gl.rest("GET", f"/projects/{pid}/boards")
        board = next((b for b in boards if b["name"] == args.board_name), None)
        if board is None:
            board = gl.rest("POST", f"/projects/{pid}/boards", {"name": args.board_name})
            print(f"board created: {args.board_name}")
        have = {(l.get("label") or {}).get("name") for l in board.get("lists", [])}
        for name, _ in STATUS:
            if name not in have:
                gl.rest("POST", f"/projects/{pid}/boards/{board['id']}/lists",
                        {"label_id": existing[name]["id"]})
        print("board columns ready")

        # existing issues and tasks (so re-runs skip them)
        found = {}
        for kind in ("issue", "task"):
            try:
                for it in gl.pages(f"/projects/{pid}/issues", {"issue_type": kind, "state": "all"}):
                    found[it["title"]] = it
            except ApiError:
                pass

        warnings = []

        def make(i, issue_type, story_key, start, due):
            title = i["gl_title"]
            if title in found:
                return found[title], False
            body = {"title": title, "description": plan.build_body(i),
                    "labels": ",".join(labels_for(i, status_for(i, story_key))),
                    "milestone_id": mile[i["mtitle"]]["id"], "due_date": due.isoformat(),
                    "issue_type": issue_type}
            owner = next((o for o in i["owners"] if o in user_ids), None)
            if owner:
                body["assignee_id"] = user_ids[owner]
            item = gl.rest("POST", f"/projects/{pid}/issues", body)
            found[title] = item
            if not gl.set_dates(item["id"], start.isoformat(), due.isoformat()):
                warnings.append(f"dates not set via GraphQL for {title[:60]} (set manually if needed)")
            print(f"created: {item.get('web_url', title)}")
            time.sleep(0.3)
            return item, True

        task_type = "issue" if args.flat else "task"
        made = 0
        for key, s in stories.items():
            lo, hi = span(key)
            parent, new = make(s, "issue", key, lo, hi)
            made += new
            for c in children[key]:
                d = when(c)
                if args.flat:
                    c["intro"] = (c["intro"] + "\n\n" if c["intro"] else "") + f"Part of: {s['gl_title']}"
                item, new = make(c, task_type, None, d, d)
                made += new
                if new and not args.flat:
                    if not gl.link_parent(item["id"], parent["id"]):
                        warnings.append(f"could not attach '{c['title'][:50]}' under '{s['gl_title']}'")
        for t in tops:
            d = when(t)
            made += make(t, "issue", None, d, d)[1]
    except ApiError as e:
        sys.exit(f"\nStopped: {e}\nRe-running is safe; created items are skipped.")

    print(f"\ndone: {made} created")
    for w in warnings:
        print("warning:", w)


if __name__ == "__main__":
    main()
