import numpy as np
import pytest

from backend.ml import train as t
from backend.ml.model import get_metrics, score_pairs
from backend.names import normalize
from backend.trade_names import load_trade_names


def test_split_has_no_company_or_family_overlap():
    companies, _ = t.build_companies(families=120)
    train, test = t.split_companies(companies)
    assert train and test
    assert {c["family"] for c in train}.isdisjoint({c["family"] for c in test})
    names = [{p[k] for p in t.build_pairs(side, 1) for k in ("a",)} for side in (train, test)]
    assert names[0].isdisjoint(names[1])


def test_noise_does_not_reveal_the_label():
    companies, _ = t.build_companies(families=200)
    pairs = t.build_pairs(companies, 1)
    missing = {y: np.mean([p["b_ar"] == "" for p in pairs if p["label"] == y]) for y in (0, 1)}
    assert abs(missing[0] - missing[1]) < 0.06


def test_metrics_are_reported_with_a_label_and_beat_the_baseline():
    m = get_metrics()
    assert "synthetic" in m["note"]
    assert m["model"]["f1"] > m["baseline"]["f1"]
    assert m["model"]["precision"] > 0.85 and m["model"]["recall"] > 0.85


def test_obvious_pairs():
    def c(en):
        return {"name_en": en, "name_ar": ""}
    same, different = score_pairs([(c("Zarimon General Trading LLC"), c("ZARIMON Gen. Trading L.L.C")),
                                   (c("Zarimon Trading LLC"), c("Bafadul Printing FZE"))])
    assert same > 0.9 and different < 0.1


def test_legal_forms_normalise():
    assert normalize("Abc Trading L.L.C.") == normalize("ABC Trdg L L C") == "abc trading llc"


def test_trade_names_reads_only_the_two_name_columns(tmp_path, capsys):
    path = tmp_path / "trade_name.csv"
    path.write_text("Licence_No,Trade_Name_EN,TRADE_NAME_AR,Owner_Name\n1,Fake One LLC,اسم,Secret Person\n"
                    "2,Fake Two LLC,,Secret Person\n", encoding="utf-8-sig")
    names = load_trade_names(path)
    assert sorted(n for n, _ in names) == ["Fake One LLC", "Fake Two LLC"]
    assert "Secret" not in str(names) and "Licence_No" in capsys.readouterr().out
    path.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="trade_name_en"):
        load_trade_names(path)
