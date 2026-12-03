"""Focus Shift β版のテスト（仕様書「12. テスト項目」に対応）"""
import os, json, re, subprocess
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.abspath(os.path.join(HERE,"..",".."))
FIX=os.path.join(HERE,"fixtures")+"/"; OUT=os.path.join(HERE,"output")+"/"; os.makedirs(OUT,exist_ok=True)
BASE=os.environ.get("PALETTA_BASE","http://localhost:8765/"); URL=BASE+"public/"
data=json.loads(subprocess.check_output(["node","-e","global.window={};['config','videos','cards','navi','reflect'].forEach(f=>require(process.argv[1]+'/public/data/'+f+'.js'));console.log(JSON.stringify({N:window.NAVI,C:window.CARDS,CFG:window.APP_CONFIG,R:window.REFLECT}))",ROOT]))
N,C,CFG,R=data["N"],data["C"],data["CFG"],data["R"]
FS=CFG["focusShift"]
FC=[c for c in C if c.get("type")=="focus"]
IDS=["focus-mock-exam","focus-past-paper","focus-familiar-ideas"]
TITLES=["模試を、次の学習につなげる","過去問を、学びの道しるべにする","初めて見る問題を、知っていることから考える"]
plain=lambda t: re.sub(r"\*\*","",t)
def rich(items):
    out=[]
    for it in items:
        if isinstance(it,str): out.append(plain(it))
        else: out+=[plain(x) for x in (it.get("ol") or it.get("ul") or [])]
    return out
def lum(rgb):
    r,g,b=[int(x)/255 for x in re.findall(r"\d+",rgb)[:3]]
    f=lambda c: c/12.92 if c<=0.03928 else ((c+0.055)/1.055)**2.4
    return 0.2126*f(r)+0.7152*f(g)+0.0722*f(b)
contrast=lambda a,b:(max(lum(a),lum(b))+0.05)/(min(lum(a),lum(b))+0.05)
noscroll=lambda pg: pg.evaluate("document.documentElement.scrollWidth<=window.innerWidth")

res=[]; errs=[]
def check(g,name,ok):
    res.append((g,name,bool(ok)))
    if not ok: print(f"FAIL [{g}] {name}")

with sync_playwright() as p:
    b=p.chromium.launch()
    ctx=b.new_context(viewport={"width":390,"height":844},accept_downloads=True); pg=ctx.new_page()
    pg.on("pageerror",lambda e: errs.append(str(e)))
    W=lambda ms=200: pg.wait_for_timeout(ms)
    def fresh():
        pg.goto(URL+"#/home"); pg.evaluate("localStorage.clear(); sessionStorage.clear()"); pg.reload(); W(300)

    # ---------- データ ----------
    check("data","3 focus cards with ids/titles", [c["id"] for c in FC]==IDS and [c["title"] for c in FC]==TITLES)
    check("data","no navi branch uses focus cards", all(not any(x in IDS for x in r.get("cards",[])+r.get("others",[])) for r in N["results"].values()))

    # ---------- カード ----------
    for c in FC:
        pg.goto(URL+"#/card/"+c["id"]); W(150)
        t=pg.inner_text(".detail")
        texts=[c["title"],plain(c["catch"]),plain(c["when"]),plain(c["easyStart"]),plain(c["reflectQ"])]+rich(c["tryFirst"])+rich(c["rethink"])
        check("cards",f"{c['id']} full text", all(x in t for x in texts))
        order=pg.evaluate("[...document.querySelectorAll('.detail .panel dt, .detail .panel .extra-label')].map(e=>e.textContent.trim())")
        check("cards",f"{c['id']} sections (見方を変えるなら)", order==["こんなときに","まず試してみよう","ここまででもOK","見方を変えるなら","振り返りの問い"])
        check("cards",f"{c['id']} badge Focus Shift, no SC category/burden", pg.inner_text(".detail-head .cat-badge")=="Focus Shift" and pg.locator(".detail .tag").count()==0 and pg.locator(".detail.cat-focus").count()==1)
        check("cards",f"{c['id']} bold rendered", "**" not in t and pg.locator(".detail dd.rich strong").count()>=1)
    pg.goto(URL+"#/card/focus-mock-exam"); W()
    check("cards","bold text exact", pg.locator(".detail dd.rich strong").first.inner_text()=="「この問題を解くために、何を知っていて、何ができる必要があった？」")
    col=pg.evaluate("getComputedStyle(document.querySelector('.detail .panel')).borderTopColor")
    check("cards","teal color (not SC/SS colors)", col=="rgb(15, 116, 128)")

    # ---------- ライブラリ ----------
    for vw in (320,390):
        c2=b.new_context(viewport={"width":vw,"height":800}); p2=c2.new_page(); p2.on("pageerror",lambda e: errs.append(str(e)))
        p2.goto(URL+"#/library"); p2.wait_for_timeout(300)
        chips=p2.locator(".lib-kind .chip")
        labels=[x.split("\n")[0].strip() for x in chips.all_inner_texts()]
        check("library",f"4 switches ({vw})", labels==["すべて","Small Change","Small Start","Focus Shift"])
        boxes=p2.evaluate("[...document.querySelectorAll('.lib-kind .chip')].map(c=>{const r=c.getBoundingClientRect();return [Math.round(r.top),Math.round(r.height),c.scrollWidth<=c.clientWidth+1,parseFloat(getComputedStyle(c).fontSize)]})")
        check("library",f"2x2, no overflow, font>=13px ({vw})", len({x[0] for x in boxes})==2 and all(x[2] for x in boxes) and min(x[3] for x in boxes)>=13 and max(x[1] for x in boxes)<=44)
        counts={}
        for v in ["all","change","start","focus"]:
            p2.click(f"button.kind-chip[data-v={v}]"); p2.wait_for_timeout(150)
            counts[v]=p2.locator(".card-item").count()
            if v=="change": check("library",f"SC filter chips kept ({vw})", p2.locator("button.chip.cat-chip").count()==3)
            if v in ("start","focus"): check("library",f"no SC filter on {v} ({vw})", p2.locator("button.chip.cat-chip").count()==0)
            if v=="focus": check("library",f"only focus cards shown ({vw})", p2.locator(".card-item h3").all_inner_texts()==TITLES and p2.locator(".card-item.cat-focus").count()==3)
            if v=="start": check("library",f"no focus cards in Small Start ({vw})", p2.locator(".card-item.cat-focus").count()==0)
            check("library",f"no h-scroll {v} ({vw})", noscroll(p2))
        check("library",f"counts 30/21/6/3 ({vw})", counts=={"all":30,"change":21,"start":6,"focus":3})
        if vw==320:
            p2.click("button.kind-chip[data-v=change]"); p2.click("button.chip.cat-math"); p2.wait_for_timeout(150)
            check("library","SC math filter = 10", p2.locator(".card-item").count()==10)
            p2.click("button.kind-chip[data-v=focus]"); p2.wait_for_timeout(150)
            check("library","switch from filtered SC -> focus clears filter", p2.locator(".card-item").count()==3)
            p2.click("button.kind-chip[data-v=all]"); p2.wait_for_timeout(150)
            ht=p2.inner_text("#view")
            check("library","focus heading text", FS["headline"] in ht and FS["desc"] in ht)
            p2.screenshot(path=OUT+"fs_library_320.png",full_page=False)
        c2.close()
    # 一覧 → カード → 元の一覧へ
    pg.goto(URL+"#/library"); W(); pg.click("button.kind-chip[data-v=focus]"); W()
    pg.click(".card-item >> nth=2"); W(); pg.click("[data-act=card-return]"); W(400)
    check("nav","card -> back to Focus Shift list", "library" in pg.url and pg.locator(".card-item").count()==3)

    # ---------- 記録 ----------
    fresh(); pg.goto(URL+"#/card/focus-past-paper"); W()
    pg.click("text=これを試してみる"); W()
    check("record","scene input with FS label/placeholder", pg.locator("#plan-scene").count()==1 and FS["sceneLabel"] in pg.inner_text("#view") and pg.get_attribute("#plan-scene","placeholder")==FS["scenePlaceholder"] and pg.locator("button.chip").count()==0)
    pg.click("text=決めた"); W()
    v=pg.inner_text("#view")
    check("record","go screen", "では、試してみよう。" in v and FS["goText"] in v and pg.locator(".go-card .cat-badge").inner_text()=="Focus Shift")
    st=pg.evaluate("JSON.parse(localStorage.getItem('manabikata-note.v1'))"); pl=st["plans"][-1]
    check("record","saved as focus, empty memo ok", pl["type"]=="focus" and pl["cardId"]=="focus-past-paper" and pl["scene"]=="" and st["activePlanId"]==pl["id"])
    pg.goto(URL+"#/home"); pg.reload(); W(300)
    check("record","persists after reload", "過去問を、学びの道しるべにする" in pg.inner_text(".active-plan"))
    # メモありで別のカード
    pg.goto(URL+"#/card/focus-mock-exam"); W(); pg.click("text=これを試してみる"); W()
    pg.fill("#plan-scene","次の模試の振り返りで"); pg.click("text=決めた"); W()
    check("record","memo on go screen", "試す場面：次の模試の振り返りで" in pg.inner_text("#view"))

    # ---------- 振り返り ----------
    pg.goto(URL+"#/home"); W(); pg.click("text=試したので振り返る"); W()
    v=pg.inner_text("#view")
    check("reflect","light 2 questions", R["start"]["tried"]["text"] in v and R["start"]["fit"]["text"] in v and all(x not in v for x in ["続けやすさ","手ごたえ"]))
    check("reflect","reflectQ shown as hint near memo", pg.locator(".reflect-hint").count()==1 and "考えるヒント：模試で見つけた課題を、普段の学習につなげられた？" in pg.inner_text(".reflect-hint") and pg.evaluate("document.querySelector('.reflect-hint').nextElementSibling.id")=="r-note")
    check("reflect","no extra input", pg.locator("textarea, input[type=text]").count()==1)
    pg.click("button.choice:has-text('まだ試せなかった')"); pg.click("button.choice:has-text('まだわからない')"); W()
    check("reflect","no reasons", pg.locator("[data-act=r-reason]").count()==0)
    pg.click("[data-act=r-save]"); W()
    check("reflect","after: 3 options", pg.locator("[data-act=start-next]").count()==3)
    pg.click("[data-act=start-next][data-v=continue]"); W()
    pg.click("text=試したので振り返る"); W()
    pg.click("button.choice:has-text('試せた') >> nth=0"); pg.click("button.choice:has-text('合っていそう')"); pg.fill("#r-note","必要だった力を一つ書けた"); pg.click("[data-act=r-save]"); W()
    pg.click("[data-act=start-next][data-v=other]"); W(400)
    check("reflect","other -> Focus Shift library", "library" in pg.url and pg.locator(".card-item").count()==3 and pg.locator(".card-item.cat-focus").count()==3)
    st=pg.evaluate("JSON.parse(localStorage.getItem('manabikata-note.v1'))"); pl=st["plans"][-1]
    check("reflect","records kind focus", [r["kind"] for r in pl["reflections"]]==["focus","focus"] and pl["reflections"][0]["done"]=="notyet" and pl["reflections"][1]["fit"]=="fit" and pl["closedReason"]=="other")

    # ---------- ノート ----------
    pg.goto(URL+"#/note"); W()
    for el in pg.query_selector_all("details.entry"): el.evaluate("e=>e.open=true")
    nt=pg.inner_text("#view")
    check("note","focus entries with badge and light labels", pg.locator(".note-cat.cat-focus").count()==2 and "試せた？" in nt and "必要だった力を一つ書けた" in nt and "次の模試の振り返りで" in nt and "続けやすさ" not in nt)
    pg.screenshot(path=OUT+"fs_note.png",full_page=True)

    # ---------- 書き出し・読み込み ----------
    pg.goto(URL+"#/data"); W()
    with pg.expect_download() as d: pg.click("text=記録をファイルに書き出す")
    d.value.save_as(OUT+"fs-export.json"); ex=json.load(open(OUT+"fs-export.json"))
    check("export","focus plans exported", sum(1 for x in ex["plans"] if x.get("type")=="focus")==2)
    c3=b.new_context(viewport={"width":390,"height":844}); p3=c3.new_page(); p3.on("pageerror",lambda e: errs.append(str(e)))
    for f in [FIX+"v0.1-export.json",FIX+"v0.2-export.json",FIX+"v0.3-export.json",OUT+"fs-export.json",OUT+"fs-export.json"]:
        p3.goto(URL+"#/data"); p3.wait_for_timeout(150); p3.set_input_files("#import-file",f); p3.wait_for_timeout(300)
    st3=p3.evaluate("JSON.parse(localStorage.getItem('manabikata-note.v1'))")
    check("import","old + focus records, no duplicates", len(st3["plans"])==6+2 and sum(1 for x in st3["plans"] if x.get("type")=="focus")==2)
    p3.goto(URL+"#/note"); p3.wait_for_timeout(300)
    check("import","note renders all", p3.locator("details.entry").count()==8)
    c3.close()

    # ---------- 回帰：Small Start・Small Change の動作 ----------
    pg.goto(URL+"#/card/start-split-study"); W()
    check("regress","SS card label 仕組みを見直すなら", "仕組みを見直すなら" in pg.inner_text(".detail") and "見方を変えるなら" not in pg.inner_text(".detail"))
    pg.click("text=これを試してみる"); W()
    check("regress","SS placeholder unchanged", pg.get_attribute("#plan-scene","placeholder")==CFG["smallStart"]["scenePlaceholder"])
    pg.click("text=決めた"); W()
    check("regress","SS go text unchanged", "いつもの授業や宿題、毎日の生活の中で試してみてください。" in pg.inner_text("#view"))
    pg.goto(URL+"#/home"); W(); pg.click("text=試したので振り返る"); W()
    check("regress","SS reflect: reflectQ in top panel, no hint", pg.locator(".reflect-hint").count()==0 and "振り返りの問い：" in pg.inner_text("#view"))
    pg.click("button.choice:has-text('試せた') >> nth=0"); pg.click("button.choice:has-text('まだわからない')"); pg.click("[data-act=r-save]"); W()
    pg.click("[data-act=start-next][data-v=other]"); W(400)
    check("regress","SS other -> Small Start library", "library" in pg.url and pg.locator(".card-item").count()==6)
    st=pg.evaluate("JSON.parse(localStorage.getItem('manabikata-note.v1'))")
    check("regress","SS reflection kind start", st["plans"][-1]["reflections"][-1]["kind"]=="start")
    pg.goto(URL+"#/home"); W()
    menu=pg.locator(".menu a b").all_inner_texts()
    check("regress","home 3 functions", menu==["今の自分を見つめる","ライブラリ","私の勉強法ノート"] and "Small Change・Small Start・Focus Shift の工夫の一覧です。" in pg.inner_text(".menu"))
    pg.click("[data-act=open-navi]"); W()
    check("regress","navi concerns unchanged (2)", pg.locator("button.choice").count()==2)

    # ---------- ダークモード ----------
    c4=b.new_context(viewport={"width":390,"height":844},color_scheme="dark",device_scale_factor=2); p4=c4.new_page()
    p4.goto(URL+"#/card/focus-familiar-ideas"); p4.wait_for_timeout(400)
    fg=p4.evaluate("getComputedStyle(document.querySelector('.detail dt')).color"); bg=p4.evaluate("getComputedStyle(document.querySelector('.detail .panel')).backgroundColor")
    check("dark","focus label contrast >= 4.5", contrast(fg,bg)>=4.5)
    p4.screenshot(path=OUT+"fs_card_dark.png",full_page=True)
    p4.goto(URL+"#/library"); p4.wait_for_timeout(300); p4.click("button.kind-chip[data-v=focus]"); p4.wait_for_timeout(300)
    p4.screenshot(path=OUT+"fs_library_dark.png",full_page=False)
    c4.close()
    b.close()

print("page errors:",errs)
groups={}
for g,n_,ok in res: groups.setdefault(g,[0,0]); groups[g][0]+=ok; groups[g][1]+=1
for g,(a,t) in groups.items(): print(f"  {g:8s} {a}/{t}")
print(f"{sum(1 for r in res if r[2])}/{len(res)} passed")
