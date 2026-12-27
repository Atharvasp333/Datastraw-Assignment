import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bench_llm.py"
spec = importlib.util.spec_from_file_location("bench_llm", SCRIPT)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)  # only defines functions; nothing runs until main()


def test_empty_and_whitespace_text_is_not_spoken():
    assert bench.spoken_text("") == ""
    assert bench.spoken_text("  \n ") == ""


def test_plain_text_is_spoken():
    assert bench.spoken_text(" Hello there") == "Hello there"
    assert bench.spoken_text("नमस्ते") == "नमस्ते"


def test_open_reasoning_block_is_not_spoken_yet():
    assert bench.spoken_text("<think>the caller wants a return") == ""


def test_finished_reasoning_block_is_removed():
    assert bench.spoken_text("<think>plan the answer</think>\n\nSure, I can help.") == "Sure, I can help."
    assert bench.spoken_text("<think>plan</think>") == ""


def test_script_covers_the_requested_models_and_languages():
    source = SCRIPT.read_text(encoding="utf-8")
    for model in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "sarvam-105b", "sarvam-105b-conversations"):
        assert f'"{model}"' in source
    assert any("\u0900" <= ch <= "\u097f" for q in bench.QUESTIONS for ch in q)  # a Devanagari question
    assert len(bench.QUESTIONS) >= bench.REQUESTS_PER_MODEL
