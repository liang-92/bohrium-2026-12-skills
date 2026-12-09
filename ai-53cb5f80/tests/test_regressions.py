"""Fixed regression tests for the three missed judgments (pytest)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import judge  # noqa: E402


def _item(case_id: str, text: str, sentence: str, paragraph_id: str, section: str) -> dict:
    packet = {
        "case_id": case_id,
        "source": {"docx": f"{case_id}_合成案例.docx", "input": "input.json"},
        "document": {
            "paragraphs": [
                {"paragraph_id": paragraph_id, "index": 1, "text": sentence}
            ]
        },
        "candidates": [],
    }
    candidate = {
        "candidate_id": f"{case_id}-X",
        "text": text,
        "paragraph_id": paragraph_id,
        "char_start": sentence.find(text),
        "char_end": sentence.find(text) + len(text),
        "occurrence": 1,
        "occurrence_total": 1,
        "sentence": sentence,
        "paragraph_text": sentence,
        "section": section,
        "comments": [],
        "source": "input",
        "anchor_status": "matched",
        "anchor_precision": "exact",
    }
    return judge.judge_candidate(packet, candidate, f"{case_id}_合成案例.docx")


def test_c01_2_keeps_clinical_clause_and_revises_only_main_clause():
    item = _item(
        "C01",
        "值得注意的是",
        "值得注意的是，该方案在临床风险防控中不可替代，具有重要的理论意义。",
        "P003",
        "睡眠限制干预的临床证据综述",
    )
    assert item["decision"] == "revise"
    assert "临床风险防控" in item["action"]
    assert "仅改主句" in item["action"]
    assert "整句删除" in item["action"]
    assert item["loss_if_deleted"].startswith("没有损失")
    assert "临床风险防控" in item["loss_if_deleted"]
    assert not item["protected_function"]


def test_c02_3_prescription_lexicon_covers_promote_and_immediately():
    assert judge.PRESCRIPTION.search("必须立即推广该恢复措施")
    item = _item(
        "C02",
        "必须立即推广",
        "因此，必须立即推广该恢复措施。",
        "P004",
        "恢复措施对草地群落的影响",
    )
    assert item["decision"] == "revise"
    assert "必须立即推广" in item["observed_feature"]


def test_c03_12_checks_important_condition_support_before_form():
    item = _item(
        "C03",
        "综上所述",
        "综上所述，制度信任是合作的重要条件。",
        "P011",
        "制度信任与合作行为的混合研究",
    )
    assert item["decision"] == "revise"
    assert "重要条件" in item["observed_feature"]
    assert "先判命题支撑" in item["observed_feature"]
