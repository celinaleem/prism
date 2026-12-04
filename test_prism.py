import io
import unittest
from unittest.mock import patch

import app
from evaluate import evaluate
from model import DEFAULT, extract_candidates, relationships, simulate
from research import Index, ingest, observations


class PrismChecks(unittest.TestCase):
    def setUp(self):
        self.d = app.analyze(app.DEMO,"Company A",True)

    def test_demo(self):
        r = self.d["rows"][2025]
        self.assertEqual([r[k]["v"] for k in ("revenue","margin","customers","runway")],[32,48,1280,11])
        self.assertEqual(self.d["opinion"],"조건부 긍정")
        self.assertTrue(all(c["ids"] for side in ("bull","bear") for c in self.d[side]["claims"]))

    def test_conflict(self):
        d = app.analyze(app.DEMO+[("추가.txt","2025년 매출 30억원".encode())],"A")
        self.assertNotIn("revenue",d["rows"][2025])
        self.assertTrue(d["conflicts"])
        self.assertIsNone(d["sim"])
        self.assertEqual(d["opinion"],"판단 유보")

    def test_units_and_period(self):
        rows,_=observations(ingest([("report.txt","2025년 매출 3200백만원\n2025년 매출 목표 88억원\n2024년 1분기 매출 9억원".encode())]))
        self.assertEqual(set(rows),{2025})
        self.assertEqual(rows[2025]["revenue"]["v"],32)

    def test_probabilities(self):
        row=self.d["rows"][2025]
        s=simulate(row,DEFAULT)
        self.assertAlmostEqual(sum(s["prob"]),1)
        self.assertEqual(simulate(row,DEFAULT),s)
        high_cost=simulate(row,dict(DEFAULT,unitcost=80))
        self.assertEqual(high_cost["prob"],s["prob"])
        self.assertGreater(high_cost["loss"],s["loss"])
        for growth,idx in ((19,0),(20,1),(50,2)):
            with self.subTest(growth=growth):
                self.assertEqual(simulate(row,dict(DEFAULT,volatility=0,acquisition=growth,churn=0))["prob"][idx],1)

    def test_graph(self):
        rows={y:{k:dict(v=v,ids=["E1"]) for k,v in (("customers",y),("revenue",2*y))} for y in range(2018,2025)}
        e=relationships(rows)[0]
        self.assertAlmostEqual(e["r"],1)
        self.assertAlmostEqual(e["beta"],2)

    def test_llm_evidence_gate(self):
        index=Index(ingest([("a.txt","2025년 연간 매출 실적은 32억원".encode())]))
        with patch("model.generate",return_value={"items":[dict(id="E1",key="revenue",quote="매출 실적은 32억원"),dict(id="E1",key="profit",quote="영업이익은 20억원")]}):
            self.assertEqual(extract_candidates(index),[(2025,"revenue",32,"E1")])
        with patch("model.generate",return_value=dict(id="E1",quote="없는 원문입니다",text="주장",x="a",y="b",sign=1)):
            from model import llm_review
            self.assertIsNone(llm_review("bull",{"claims":[]},{"claims":[]},index))

    def test_formats(self):
        from openpyxl import Workbook
        from pptx import Presentation
        from pptx.util import Inches
        from reportlab.pdfgen.canvas import Canvas
        wb=Workbook()
        wb.active.append(["연도","매출(억원)"])
        wb.active.append([2025,32])
        xlsx=io.BytesIO()
        wb.save(xlsx)
        slide_deck=Presentation()
        slide=slide_deck.slides.add_slide(slide_deck.slide_layouts[6])
        slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1)).text="2025년 매출 32억원"
        pptx=io.BytesIO()
        slide_deck.save(pptx)
        pdf=io.BytesIO()
        canvas=Canvas(pdf)
        canvas.drawString(40,600,"External LLM risk")
        canvas.save()
        chunks=ingest([("a.xlsx",xlsx.getvalue()),("b.pptx",pptx.getvalue()),("c.pdf",pdf.getvalue())])
        self.assertEqual(len(observations(chunks)[0][2025]["revenue"]["ids"]),2)
        self.assertEqual(Index(chunks).search("LLM")[0]["loc"],"p.1")

    def test_evaluate(self):
        r=evaluate([dict(prob_bear_base_bull=[0,0,1],realized_growth_pct=50,citation_labels=[True,False],
                         numeric_labels=[dict(expected=3,extracted=None)])])
        self.assertEqual([v["score"] for v in r.values()],[0,.5,0])


if __name__=="__main__":
    unittest.main()

