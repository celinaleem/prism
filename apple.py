"""Apple FY2026 Form 10-K snapshot. Statement values in millions of USD."""
import random
from math import isfinite

URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm"
# Products, services, product cost of sales, service cost of sales, operating expenses
STATEMENTS = {
    2024: (294866, 96169, 185233, 25119, 57467),
    2025: (307003, 109158, 194116, 26844, 62151),
    2026: (355533, 123301, 215874, 29358, 75539),
}
DEFAULTS = dict(product=10, service=13, volatility=8)


def simulate_apple(params):
    product, service, spread = (float(params.get(k, v)) for k,v in DEFAULTS.items())
    if not all(isfinite(x) for x in (product,service,spread)) or not (-50<=product<=50 and -50<=service<=50 and 0<=spread<=30):
        raise ValueError("제품·서비스 성장률 또는 변동성 범위를 확인하세요.")
    p,s,*_ = STATEMENTS[2026]
    rng = random.Random(42)
    totals, counts = [], [0,0,0]
    for _ in range(10000):
        sales = p*max(0,1+rng.gauss(product,spread)/100)+s*max(0,1+rng.gauss(service,spread)/100)
        growth = sales/(p+s)-1
        counts[2 if growth>=.10-1e-12 else 0 if growth < -1e-12 else 1] += 1
        totals.append(sales/1000)
    totals.sort()
    return dict(prob=[c/10000 for c in counts],p10=totals[999],p50=totals[4999],p90=totals[8999])


def profile():
    rows, chunks = {}, []
    def evidence(loc, text):
        ref = f"E{len(chunks)+1}"
        chunks.append(dict(id=ref,source="Apple FY2026 Form 10-K",loc=loc,text=text,url=URL))
        return ref
    for year,(p,s,pc,sc,opex) in STATEMENTS.items():
        ref=evidence(f"Item 8 · Consolidated Statements of Operations · FY{year}",
                     f"FY{year} · 공시 표 발췌 정리 (백만 달러) · 제품 매출 {p:,}, 서비스 매출 {s:,}, 제품 매출원가 {pc:,}, 서비스 매출원가 {sc:,}, 영업비용 {opex:,}.")
        rev,cost=p+s,pc+sc
        values=dict(revenue=rev/1000,cogs=cost/1000,services=s/1000,products=p/1000,
                    profit=(rev-cost-opex)/1000,margin=100*(1-cost/rev))
        rows[year]={k:dict(v=v,ids=[ref]) for k,v in values.items()}
    mix=evidence("Item 7 · Gross Margin", "FY2026 서비스 매출총이익률은 76.2%, 제품은 39.3%였다. 제품 수익성에는 제품 구성과 관세 환급이 기여했고 메모리 등 원가 상승이 일부 상쇄했다.")
    phone=evidence("Item 7 · Products and Services Performance", "FY2026 iPhone 매출은 254,098백만 달러였다. Apple은 Pro 모델 매출 증가를 전년 대비 성장 요인으로 설명했다.")
    def case(items,question):
        return dict(claims=[dict(text=t,ids=ids,status="공시 기반 해석") for t,ids in items],
                    evidence=list(dict.fromkeys(i for _,ids in items for i in ids)),question=question)
    bull=case([("서비스 매출이 12.96% 증가했다. 서비스 마진이 제품 마진보다 높아 사업 구성 변화가 전사 수익성에 영향을 준다.",["E2","E3",mix]),
               ("제품 매출도 전년보다 증가했고, Pro 모델이 iPhone 성장에 기여했다.",["E2","E3",phone])],
              "서비스 성장과 서비스 마진을 각각 얼마나 유지할 수 있는가?")
    bear=case([("iPhone이 전체 매출의 약 53%를 차지해 교체 수요가 약해지면 전사 성장도 둔화될 수 있다.",["E3",phone]),
               ("제품 마진 개선에는 관세 환급 효과가 포함됐다. 메모리 원가 상승이 지속될 경우 개선 폭이 줄어들 수 있다.",[mix])],
              "관세 환급 효과를 제외한 제품 마진과 메모리 원가 민감도는 어느 정도인가?")
    graph=[dict(x=x,y=y,sign=sign,hypothesis=h,ids=ids,n=n,r=None) for x,y,sign,h,ids,n in [
        ("제품 매출","전체 매출",1,"서비스 매출이 같다면 제품 매출 증가는 전사 매출 증가로 이어집니다.",["E1","E2","E3"],3),
        ("서비스 매출 비중","전사 매출총이익률",1,"부문별 마진이 일정하면 고마진 서비스 비중 상승이 전사 마진을 높입니다.",[mix],3),
        ("메모리 원가","제품 마진",-1,"판매가격과 제품 구성이 같다면 메모리 가격 상승은 제품 마진을 낮춥니다.",[mix],0)]]
    return dict(company="Apple Inc.",apple=True,year=2026,rows=rows,chunks=chunks,conflicts=[],graph=graph,
                bull=bull,bear=bear,sim=simulate_apple(DEFAULTS),defaults=DEFAULTS,
                opinion="실적 개선 · 가치평가 유보",warnings=[])
