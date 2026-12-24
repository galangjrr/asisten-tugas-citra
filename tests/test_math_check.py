import asyncio

from agents import generator
from tools.math_check import find_arithmetic_errors as check


def test_wrong_sum_is_found():
    errors = check("Jumlah data (∑ x_i) = 12 + 15 + 11 + 18 + 20 + 15 + 14 + 17 + 19 + 13 = 144")
    assert len(errors) == 1 and errors[0].endswith("seharusnya 154")
    assert check("Langkah 1: 7 × 8 = 54")
    assert check("s² = 82,4 / 9 = 10,2")
    assert check("F = 5 × 3 = 16 N")


def test_correct_or_unreadable_lines_are_left_alone():
    for line in (
        "x̄ = 154 / 10 = 15,4", "s = √(9,1556) ≈ 3,026", "500.000 × 1,26973465 = 634.867,325", "24 × Rp2.353.673,61 = Rp56.488.166,64",
        "2(2) + (-1) - 3 = 4 - 1 - 3 = 0 (Terbukti)", "1. (12 - 15,4)² = (-3,4)² = 11,56", "1000 / 3 = 333.33", "2x + 3 = 5",
        "7 × 7 = 49 ≡ 10 (mod 13)", "9⁹⁹⁹⁹⁹⁹⁹ × 2 = 1", "tahun 2020-2021 = dua semester", "8 × 0,3 = 2,4",
    ):
        assert check(line) == [], line


def test_wrong_section_is_rewritten_and_kept_only_if_better(monkeypatch):
    sections = [{"heading": "1.", "content": "2 + 2 = 5"}, {"heading": "2.", "content": "3 + 3 = 6"}]
    replies = iter(["2 + 2 = 4", "2 + 2 = 7"])
    seen = []

    async def fake_rewrite(topic, secs, index, **kwargs):
        seen.append((index, kwargs["instruction"]))
        return {"heading": secs[index]["heading"], "content": next(replies)}

    monkeypatch.setattr(generator, "rewrite_section", fake_rewrite)
    fixed = asyncio.run(generator.fix_arithmetic("hitung", sections))
    assert [s["content"] for s in fixed] == ["2 + 2 = 4", "3 + 3 = 6"]
    assert seen[0][0] == 0 and "seharusnya 4" in seen[0][1] and len(seen) == 1
    assert asyncio.run(generator.fix_arithmetic("hitung", sections))[0]["content"] == "2 + 2 = 5"
