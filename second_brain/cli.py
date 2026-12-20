import argparse, ast, hashlib, json, os, re, sqlite3, subprocess, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.cwd()
NOTES, INBOX, TRYOUTS = ROOT/"notes", ROOT/"inbox", ROOT/"tryouts"
DB = ROOT/"second_brain.db"
AUDIT = ROOT/"audit.log"
TOPICS = {"claude-code":["claude","compact","subagent"],"agents":["agent","langgraph","mcp"],"cost":["cost","token","cache"],"evals":["eval","verdict","test"],"finance":["finance","forecast","budget"]}

def audit(action, detail):
    AUDIT.write_text((AUDIT.read_text() if AUDIT.exists() else "")+f"{datetime.now(timezone.utc).isoformat()} {action} {detail}\n")

def slug(s): return re.sub(r"[^a-z0-9]+","-",s.lower()).strip("-")[:60] or "note"
def tags_for(text, extra=()):
    t=text.lower(); out=set(extra)
    for k,words in TOPICS.items():
        if any(w in t for w in words): out.add(k)
    return sorted(out)

def llm_summary(text):
    url=os.getenv("SECOND_BRAIN_LLM_URL"); model=os.getenv("SECOND_BRAIN_LLM_MODEL")
    if not url or not model: return None
    try:
        req=urllib.request.Request(url.rstrip("/")+"/chat/completions",data=json.dumps({"model":model,"messages":[{"role":"user","content":"Summarize in 3 bullets, extract try-this steps:\n"+text[:6000]}]}).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+os.getenv("SECOND_BRAIN_LLM_KEY","local")})
        with urllib.request.urlopen(req,timeout=30) as r: return json.load(r)["choices"][0]["message"]["content"]
    except Exception as e: return f"(LLM unavailable: {e})"

def index_note(path,title,body,tags):
    con=sqlite3.connect(DB); con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS notes USING fts5(path,title,body,tags)")
    con.execute("DELETE FROM notes WHERE path=?", (str(path),)); con.execute("INSERT INTO notes VALUES(?,?,?,?)",(str(path),title,body," ".join(tags))); con.commit(); con.close()

def save_note(text, source="capture", extra_tags=()):
    NOTES.mkdir(exist_ok=True); title=text.strip().splitlines()[0][:80]; tags=tags_for(text,extra_tags)
    summary=llm_summary(text) or "\n".join("- "+l.strip() for l in text.strip().splitlines()[:5] if l.strip() and not l.strip().startswith("```"))
    name=f"{datetime.now():%Y-%m-%d}-{slug(title)}-{hashlib.sha1(text.encode()).hexdigest()[:6]}.md"; path=NOTES/name
    body=f"---\ntitle: {title}\nsource: {source}\ntags: {tags}\ncreated: {datetime.now(timezone.utc).isoformat()}\n---\n\n# {title}\n\n## Summary\n{summary}\n\n## Original\n{text}\n\n## Try this\n- [ ] Reproduce in sandbox\n- [ ] Record PASS/FAIL evidence\n"
    path.write_text(body); index_note(path,title,body,tags); audit("capture",str(path)); print(path); return path

def main():
    p=argparse.ArgumentParser(prog="second-brain"); s=p.add_subparsers(dest="cmd",required=True)
    c=s.add_parser("capture"); c.add_argument("text"); c.add_argument("--tag",action="append",default=[])
    i=s.add_parser("ingest"); i.add_argument("path")
    a=s.add_parser("ask"); a.add_argument("query")
    t=s.add_parser("tryout"); t.add_argument("note"); t.add_argument("--approve",action="store_true")
    s.add_parser("reindex",help="rebuild the search index from existing notes/*.md (no new notes written)")
    args=p.parse_args()
    if args.cmd=="capture": save_note(args.text,extra_tags=args.tag)
    elif args.cmd=="reindex":
        n=0
        for f in sorted(NOTES.glob("*.md")):
            body=f.read_text(errors="ignore")
            m=re.search(r"^title: (.*)$",body,re.M); title=m.group(1).strip() if m else f.stem
            m=re.search(r"^tags: (\[.*\])$",body,re.M)
            try: tags=ast.literal_eval(m.group(1)) if m else []
            except (ValueError,SyntaxError): tags=[]
            index_note(f,title,body,tags); n+=1
        audit("reindex",f"{n} notes"); print(f"Reindexed {n} notes.")
    elif args.cmd=="ingest":
        for f in Path(args.path).rglob("*"):
            if f.is_file() and f.suffix in {".md",".txt"}: save_note(f.read_text(errors="ignore"),source=str(f))
    elif args.cmd=="ask":
        con=sqlite3.connect(DB); rows=con.execute("SELECT path,title,snippet(notes,2,'[',']','...',20) FROM notes WHERE notes MATCH ? LIMIT 5",(args.query,)).fetchall()
        for path,title,snip in rows: print(f"- {title}\n  {snip}\n  {path}")
        if not rows: print("No matches. Capture something first.")
    elif args.cmd=="tryout":
        if not args.approve: print("BLOCKED: re-run with --approve after reviewing the note."); return
        text=Path(args.note).read_text(); blocks=re.findall(r"```(?:bash|sh)\n(.*?)```",text,re.S)
        TRYOUTS.mkdir(exist_ok=True); out=TRYOUTS/(slug(Path(args.note).stem)+"-result.md")
        if not blocks: out.write_text("# Tryout\n\nNo bash block found. Verdict: BLOCK\n"); print(out); return
        r=subprocess.run(blocks[0],shell=True,capture_output=True,text=True,timeout=60,cwd=ROOT)
        verdict="PASS" if r.returncode==0 else "BLOCK"
        out.write_text(f"# Tryout\n\nVerdict: {verdict}\nExit: {r.returncode}\n\n## Stdout\n```\n{r.stdout}\n```\n## Stderr\n```\n{r.stderr}\n```\n")
        audit("tryout",f"{args.note} {verdict}"); print(out,verdict)
