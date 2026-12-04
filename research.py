"""Document ingestion, lexical retrieval and auditable annual observations."""
import csv
import io
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

METRICS = {
    "revenue": ("매출액|매출|revenue", "억원"),
    "cogs": ("매출원가|cost of revenue|cogs", "억원"),
    "profit": ("영업이익|operating profit", "억원"),
    "fixed": ("고정비|fixed costs?", "억원"),
    "customers": ("유료 고객 수|고객 수|paid customers", "명"),
    "runway": ("현금 소진 기간|런웨이|cash runway|runway", "개월"),
    "margin": ("매출총이익률|gross margin", "%"),
    "market": ("시장 규모|시장규모|market size", "억원"),
}
YEAR = re.compile(r"(?<!\d)(20\d{2})(?!\d)")
NUMBER = r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
UNIT = r"(억원|백만원|천만원|만원|조원|천원|원|명|개월|%)"
SCALE = {"억원":1, "조원":10000, "천만원":.1, "백만원":.01, "만원":.0001, "천원":.00001, "원":1e-8}


def decode(raw):
    for charset in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(charset)
        except UnicodeDecodeError:
            continue
    raise ValueError("텍스트 인코딩은 UTF-8 또는 CP949를 사용하세요.")


def tabulate(rows):
    rows = iter(rows)
    header = next(rows, [])
    if len(header) < 2:
        raise ValueError("표에는 연도 열과 지표 열이 필요합니다.")
    for i, row in enumerate(rows, 2):
        if not any(v is not None and str(v).strip() for v in row):
            continue
        yield f"행 {i}", " · ".join(f"{k} {v}" for k, v in zip(header, row) if v is not None)


def sections(name, raw):
    ext = Path(name).suffix.lower()
    buf = io.BytesIO(raw)
    if ext == ".pdf":
        from pypdf import PdfReader
        for i, page in enumerate(PdfReader(buf).pages, 1):
            yield f"p.{i}", page.extract_text() or ""
    elif ext == ".pptx":
        from pptx import Presentation
        for i, slide in enumerate(Presentation(buf).slides, 1):
            yield f"슬라이드 {i}", "\n".join(s.text for s in slide.shapes if s.has_text_frame)
            for s in slide.shapes:
                if s.has_table:
                    for loc, txt in tabulate([[c.text for c in row.cells] for row in s.table.rows]):
                        yield f"슬라이드 {i} {loc}", txt
    elif ext == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(buf, read_only=True, data_only=True)
        for ws in wb.worksheets:
            for loc, txt in tabulate(ws.values):
                yield f"{ws.title} {loc}", txt
    elif ext == ".csv":
        yield from tabulate(csv.reader(io.StringIO(decode(raw))))
    elif ext in (".md", ".txt"):
        for i, para in enumerate(decode(raw).splitlines(), 1):
            yield f"행 {i}", para
    else:
        raise ValueError(f"지원하지 않는 형식입니다. {ext}")


def ingest(files):
    chunks = []
    for name, raw in files:
        start = len(chunks)
        for loc, txt in sections(name, raw):
            for line in txt.splitlines():
                for offset in range(0, len(line), 1200):
                    body = line[offset:offset+1200].strip()
                    if body:
                        chunks.append(dict(id=f"E{len(chunks)+1}", source=name, loc=loc, text=body))
                    if len(chunks) > 12000:
                        raise ValueError("한 번에 최대 12,000개 문단을 분석합니다.")
        if start == len(chunks):
            raise ValueError(f"{name}에서 텍스트를 읽을 수 없습니다. 스캔본에는 OCR이 필요합니다.")
    return chunks


def tokens(s):
    words = re.findall(r"[a-z0-9]+|[가-힣]+", s.lower())
    return words + [w[i:i+2] for w in words if re.fullmatch("[가-힣]+", w) for i in range(len(w)-1)]


class Index:
    def __init__(self, chunks):
        self.chunks = chunks
        self.tf = [Counter(tokens(c["text"])) for c in chunks]
        self.df = Counter(t for row in self.tf for t in row)
        self.lengths = [sum(row.values()) for row in self.tf]
        self.avg = sum(self.lengths) / max(1, len(chunks)) or 1

    def search(self, query, k=6):
        terms = set(tokens(query))
        hits = []
        for c, counts, length in zip(self.chunks, self.tf, self.lengths):
            score = 0
            for t in terms.intersection(counts):
                idf = math.log1p((len(self.tf)-self.df[t]+.5)/(self.df[t]+.5))
                score += idf * counts[t] * 2.2 / (counts[t]+1.2*(.25+.75*length/self.avg))
            if score:
                hits.append((score, c))
        return [c for _, c in sorted(hits, key=lambda item:-item[0])[:k]]


def observations(chunks, candidates=()):
    by_key = defaultdict(list)
    for year, key, value, ref in candidates:
        by_key[year, key].append((value, ref))
    for c in chunks:
        s = c["text"]
        years = set(YEAR.findall(s))
        if len(years) != 1 or re.search(r"분기|반기|월간|20\d\d[-./]\d|계획|목표|예상|전망|추정|forecast|target|\bQ[1-4]\b", s, re.I):
            continue
        year = int(years.pop())
        for key, (aliases, unit) in METRICS.items():
            # Normal prose uses a trailing unit. Column headings may put it first.
            pattern = rf"(?:{aliases})(?:은|는|이|가)?\s*[:=]?\s*(?:\(\s*{UNIT}\s*\)\s*({NUMBER})|({NUMBER})\s*{UNIT})"
            for m in re.finditer(pattern, s, re.I):
                prefix, first, second, suffix = m.groups()
                u = prefix or suffix
                if u != unit and not (unit == "억원" and u in SCALE):
                    continue
                val = float((first or second).replace(",", "")) * SCALE.get(u, 1)
                if not math.isfinite(val) or (key not in ("profit", "margin") and val < 0):
                    continue
                by_key[year, key].append((round(val, 8), c["id"]))
    rows, conflicts = {}, []
    for (year, key), items in sorted(by_key.items()):
        row = rows.setdefault(year, {})
        ids = [i for _, i in items]
        if len({v for v, _ in items}) > 1:
            conflicts.append(dict(year=year, key=key, ids=ids))
        else:
            row[key] = dict(v=items[0][0], ids=ids)
    for year, row in rows.items():
        if "revenue" in row and "cogs" in row and row["revenue"]["v"] > 0:
            value = 100*(1-row["cogs"]["v"]/row["revenue"]["v"])
            ids = sorted(set(row["revenue"]["ids"]+row["cogs"]["ids"]))
            if "margin" in row and abs(value-row["margin"]["v"]) > .51:
                conflicts.append(dict(year=year,key="margin",ids=ids+row.pop("margin")["ids"]))
            elif not any(c["year"]==year and c["key"]=="margin" for c in conflicts):
                row.setdefault("margin", dict(v=round(value, 4), ids=ids))
    return rows, conflicts

