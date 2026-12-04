"""PRISM local dashboard. Run python app.py."""
import argparse
import base64
import json
import os
import secrets
import threading
import webbrowser
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from model import DEFAULT, analyst, extract_candidates, llm_review, relationships, simulate
from research import Index, ingest, observations
from apple import profile as apple_profile, simulate_apple

ROOT = Path(__file__).resolve().parent
DEMO = [
    ("Company A 재무제표.csv", """연도,매출(억원),매출원가(억원),유료 고객 수(명),영업이익(억원),고정비(억원)
2023,12.5,4.25,510,-2.75,11
2024,20,7.6,800,-3.6,16
2025,32,16.64,1280,-4.64,20""".encode()),
    ("Company A IR.txt", """2025년 말 런웨이 11개월. 매출채권 회수 일정에 따라 다음 라운드의 시점이 달라질 수 있다.
기술력: 자체 개발한 라우팅 모듈로 외부 LLM 호출을 줄이는 실험을 진행 중이다.
위험 요인: 유료 고객의 사용량이 늘면서 외부 LLM 추론 비용도 증가했다.
산업 전망: 기업용 AI 도입 수요를 성장 기회로 보고 있다. 시장 규모의 독립 검증 자료는 제공하지 않았다.""".encode()),
]
sessions = OrderedDict()
lock = threading.Lock()


def analyze(files, company, demo=False, use_llm=False):
    chunks = ingest(files)
    index = Index(chunks)
    warnings = []
    candidates = []
    if use_llm:
        if not os.getenv("PRISM_MODEL"):
            raise ValueError("로컬 Ollama 모델 이름을 PRISM_MODEL로 설정한 후 서버를 시작하세요.")
        try:
            candidates = extract_candidates(index)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            warnings.append(f"LLM 지표 추출 실패 ({type(exc).__name__}). 단위 기반 추출을 적용했습니다.")
    rows, conflicts = observations(chunks,candidates)
    graph = relationships(rows)
    bull, bear = (analyst(role, rows, index) for role in ("bull","bear"))
    if use_llm:
        for role, own, other in (("bull",bull,bear),("bear",bear,bull)):
            try:
                edge = llm_review(role,own,other,index)
                if edge:
                    graph.append(edge)
                else:
                    warnings.append(f"{role} 모델 응답에 검증 가능한 인용이 없습니다.")
            except (ValueError, OSError, KeyError, TypeError) as exc:
                warnings.append(f"{role} 로컬 모델 응답 실패 ({type(exc).__name__}). 수치 검증 결과만 표시합니다.")
    year = max(rows, default=None)
    last = rows.get(year,{})
    sim = simulate(last,DEFAULT)
    ready = (sim and rows.get(year-1,{}).get("revenue") and "margin" in last and not conflicts)
    opinion = "판단 유보"
    if ready:
        opinion = "조건부 긍정" if last["revenue"]["v"]>rows[year-1]["revenue"]["v"] and last["margin"]["v"]>0 else "보수적 검토"
    key = secrets.token_urlsafe(20)
    with lock:
        sessions[key] = (index,last,False)
        if len(sessions)>20:
            sessions.popitem(last=False)
    return dict(session=key,company=company, demo=demo,rows=rows,conflicts=conflicts,
                chunks=chunks,graph=graph,bull=bull,bear=bear,year=year,sim=sim,defaults=DEFAULT,
                opinion=opinion,warnings=warnings,llm=bool(os.getenv("PRISM_MODEL")))


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, mime="application/json; charset=utf-8"):
        if not isinstance(body,bytes):
            body = json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        pages = {"/":("index.html","text/html"),"/ui.js":("ui.js","text/javascript"),"/style.css":("style.css","text/css")}
        if self.path not in pages:
            return self.reply(404,{})
        name, mime = pages[self.path]
        self.reply(200,(ROOT/name).read_bytes(),mime+"; charset=utf-8")

    def do_POST(self):
        host = self.headers.get("Host","")
        allowed = {f"{h}:{self.server.server_port}" for h in ("127.0.0.1","localhost")}
        if host not in allowed or self.headers.get("Origin",f"http://{host}") != f"http://{host}" or self.headers.get_content_type()!="application/json":
            return self.reply(403,{"error":"로컬 대시보드에서 요청하세요."})
        try:
            length = int(self.headers.get("Content-Length",0))
            if not 0 < length <= 24*1024*1024:
                raise ValueError("업로드는 합계 16MB까지 지원합니다.")
            data = json.loads(self.rfile.read(length))
            if self.path=="/apple":
                result = apple_profile()
                key = secrets.token_urlsafe(20)
                with lock:
                    sessions[key] = (Index(result["chunks"]),None,True)
                    if len(sessions)>20:
                        sessions.popitem(last=False)
                result.update(session=key,llm=bool(os.getenv("PRISM_MODEL")))
            elif self.path=="/demo":
                result = analyze(DEMO,"Company A",True)
            elif self.path=="/analyze":
                files = [(f["name"],base64.b64decode(f["data"],validate=True)) for f in data["files"]]
                if not 1<=len(files)<=20 or sum(len(raw) for _,raw in files)>16*1024*1024:
                    raise ValueError("문서 1~20개, 합계 16MB까지 선택하세요.")
                result = analyze(files,str(data["company"]).strip() or "분석 기업",use_llm=data.get("llm") is True)
            else:
                with lock:
                    session = sessions.get(data.get("session"))
                if session is None:
                    raise ValueError("세션이 만료되었습니다. 문서를 다시 분석하세요.")
                index, last, apple = session
                if self.path=="/search":
                    result = index.search(data["query"])
                elif self.path=="/simulate":
                    result = simulate_apple(data["params"]) if apple else simulate(last,data["params"])
                else:
                    return self.reply(404,{})
            self.reply(200,result)
        except Exception as exc:
            self.reply(400,dict(error=f"분석 요청을 처리할 수 없습니다. {exc}"))


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--port",type=int,default=8765)
    cli.add_argument("--open",action="store_true")
    args = cli.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    url = f"http://127.0.0.1:{server.server_port}"
    print("PRISM", url,flush=True)
    if args.open:
        webbrowser.open(url)
    server.serve_forever()

