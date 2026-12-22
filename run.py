#!/usr/bin/env python3
"""UK visa-sponsor job agent.

  python run.py update            # one full run (sponsors -> jobs -> AI -> export -> email)
  python run.py update --no-ai --no-email

  Filters are applied while searching (they also default from config.toml [filters]):
  python run.py update --category ai --category devops --type internship --type graduate
  python run.py update --category data --location london --keyword python --hide-no-sponsorship

  python run.py search --category ai --type internship   # query what's already collected
  python run.py loop --hours 6    # keep running, update every 6 hours
  python run.py discover --limit 2000   # find more company career boards among sponsors
  python run.py sponsor "Monzo"   # is this company a licensed sponsor?
  python run.py stats
  python run.py serve             # the agent in your web browser
"""
from __future__ import annotations

import argparse
import logging
import time

from agent import classify, db, discover, pipeline, sponsors
from agent.filters import JOB_TYPES, Filters


def add_filter_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("search filters (repeat a flag for several values)")
    g.add_argument("--category", "-c", action="append", dest="categories", metavar="NAME",
                   help="e.g. ai, devops, data, software, cyber, mobile, frontend, backend, qa, embedded, product")
    g.add_argument("--type", "-t", action="append", dest="job_types", metavar="TYPE",
                   help="internship, graduate, apprenticeship, full-time, contract, part-time")
    g.add_argument("--location", "-l", action="append", dest="locations", metavar="PLACE", help="e.g. london, manchester, remote")
    g.add_argument("--keyword", "-k", action="append", dest="keywords", metavar="WORD", help="must appear in title or description")
    g.add_argument("--exclude", "-x", action="append", metavar="WORD", help="skip titles containing this, e.g. senior, lead")
    g.add_argument("--hide-no-sponsorship", action="store_true", help="drop ads that say they won't sponsor")


def filter_overrides(args) -> dict:
    keys = ("categories", "job_types", "locations", "keywords", "exclude", "hide_no_sponsorship")
    return {k: getattr(args, k) for k in keys if getattr(args, k, None)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("update")
    u.add_argument("--no-ai", action="store_true")
    u.add_argument("--no-email", action="store_true")
    add_filter_args(u)
    lp = sub.add_parser("loop")
    lp.add_argument("--hours", type=float, default=6)
    add_filter_args(lp)
    se = sub.add_parser("search", help="list collected jobs matching filters")
    add_filter_args(se)
    se.add_argument("--limit", type=int, default=50)
    sub.add_parser("categories", help="list category and job type names")
    d = sub.add_parser("discover")
    d.add_argument("--limit", type=int, default=500)
    d.add_argument("--filter", help="regex on sponsor name (default: tech-looking names)")
    s = sub.add_parser("sponsor")
    s.add_argument("name")
    sub.add_parser("stats")
    sv = sub.add_parser("serve", help="open the agent in your web browser")
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--no-browser", action="store_true")
    sv.add_argument("--every", type=float, default=0, metavar="HOURS",
                    help="also update every N hours and notify you about new matches (e.g. --every 6)")
    cu = sub.add_parser("cloud-update", help="(GitHub Actions) fetch the job snapshot from Supabase, update it, upload it again")
    cu.add_argument("--no-ai", action="store_true")
    ci = sub.add_parser("cloud-import", help="copy a local account's data into the Supabase account with the same email")
    ci.add_argument("email")
    sub.add_parser("users", help="list accounts")
    rp = sub.add_parser("reset-password", help="set a new password for an account (asks for it)")
    rp.add_argument("email")
    args = p.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    pipeline.load_env()

    if args.cmd == "update":
        print(pipeline.run_update(use_ai=not args.no_ai, email=not args.no_email, **filter_overrides(args)))
    elif args.cmd == "loop":
        while True:
            try:
                print(pipeline.run_update(**filter_overrides(args)))
            except Exception:
                logging.exception("Update failed; will retry next cycle")
            time.sleep(args.hours * 3600)
    elif args.cmd == "search":
        cfg = pipeline.load_config()
        flt = Filters.build(cfg, pipeline.categories(cfg), **filter_overrides(args))
        con = db.connect(pipeline.DATA / "jobs.db")
        rows = [r for r in con.execute("SELECT * FROM jobs WHERE active=1 ORDER BY first_seen DESC") if flt.match_row(r)]
        print(f"{len(rows)} open jobs match ({flt.describe()})\n")
        for r in rows[: args.limit]:
            emails = ", ".join(__import__("json").loads(r["emails"] or "[]"))
            print(f"• {r['title']} — {r['company']} · {r['location']}")
            print(f"  {r['category']} · {r['job_type']} · {r['sponsorship_signal']}{' · ' + r['salary'] if r['salary'] else ''}")
            print(f"  Apply: {r['url']}" + (f"   Email: {emails}" if emails else ""))
        if len(rows) > args.limit:
            print(f"\n… {len(rows) - args.limit} more (use --limit, or open output/jobs.html)")
    elif args.cmd == "categories":
        cfg = pipeline.load_config()
        print("Categories:", *pipeline.categories(cfg), "Other", sep="\n  ")
        print("Job types:", *JOB_TYPES, sep="\n  ")
    elif args.cmd == "discover":
        reg = sponsors.latest(pipeline.DATA, pipeline.session())
        n = discover.discover(reg, pipeline.session(), pipeline.DATA / "boards.json", args.limit, args.filter)
        print(f"Found {n} new career boards; they'll be included in the next update.")
    elif args.cmd == "sponsor":
        reg = sponsors.latest(pipeline.DATA, pipeline.session())
        hit = reg.lookup(args.name)
        if hit:
            print(f"YES: {hit.name} ({hit.town}) — routes: {', '.join(sorted(hit.routes))}; {', '.join(sorted(hit.ratings))}")
        else:
            print(f"No exact match for '{args.name}' in register {reg.release}. Similar names:")
            key = sponsors.normalise(args.name)
            for s in [s for s in reg.iter_unique() if key and key in sponsors.normalise(s.name)][:15]:
                print("  -", s.name, "|", s.town)
    elif args.cmd == "serve":
        from agent import web
        web.serve(args.port, open_browser=not args.no_browser, every_hours=args.every)
    elif args.cmd == "cloud-update":
        from agent import cloud
        if not cloud.enabled():
            raise SystemExit("Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY first.")
        v = cloud.pull_snapshot(pipeline.DATA)
        logging.info("Starting from snapshot %s", v or "(none yet: first run)")
        print(pipeline.run_update(use_ai=not args.no_ai, email=False))
        print(cloud.push_snapshot(pipeline.DATA))
    elif args.cmd == "cloud-import":
        from agent import cloud
        print(cloud.import_local(args.email))
    elif args.cmd == "users":
        from agent import auth
        for r in auth.list_users():
            print(f"  {r['created'][:10]}  {r['email']}  {r['name']}")
    elif args.cmd == "reset-password":
        import getpass
        from agent import auth
        pw = getpass.getpass("New password (8+ characters): ")
        try:
            auth.set_password(args.email, pw)
        except auth.AuthError as e:
            raise SystemExit(str(e))
        print("Password changed. Existing sign-ins for that account were signed out.")
    elif args.cmd == "stats":
        con = db.connect(pipeline.DATA / "jobs.db")
        print("Open jobs by category:")
        for r in con.execute("SELECT category, COUNT(*) n FROM jobs WHERE active=1 GROUP BY 1 ORDER BY 2 DESC"):
            print(f"  {r['n']:6}  {r['category']}")
        print("Open jobs by type:")
        for r in con.execute("SELECT job_type, COUNT(*) n FROM jobs WHERE active=1 GROUP BY 1 ORDER BY 2 DESC"):
            print(f"  {r['n']:6}  {r['job_type']}")
        last = con.execute("SELECT * FROM runs ORDER BY started DESC LIMIT 1").fetchone()
        if last:
            print(f"Last run {last['started']}: fetched {last['fetched']}, at sponsors {last['matched']}, new {last['new']}")


if __name__ == "__main__":
    main()
