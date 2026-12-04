"""Score a held-out, human-labelled JSON evaluation set. See README.md."""
import json
import math
import sys
from statistics import mean
from model import brier


def evaluate(records):
    scores = {"multiclass_brier": [], "citation_precision": [], "numeric_accuracy": []}
    for row in records:
        if "realized_growth_pct" in row:
            growth = row["realized_growth_pct"]
            scores["multiclass_brier"].append(brier(row["prob_bear_base_bull"], 2 if growth>=50 else 1 if growth>=20 else 0))
        for correct in row.get("citation_labels", []):
            if type(correct) is not bool:
                raise ValueError("citation_labels에는 true/false를 사용하세요.")
            scores["citation_precision"].append(int(correct))
        for item in row.get("numeric_labels", []):
            value = item.get("extracted")
            scores["numeric_accuracy"].append(value is not None and math.isclose(value,item["expected"],abs_tol=1e-8))
    return {k:dict(n=len(v),score=mean(v) if v else None) for k,v in scores.items()}


if __name__=="__main__":
    with open(sys.argv[1],encoding="utf-8-sig") as f:
        print(json.dumps(evaluate(json.load(f)),indent=2))

