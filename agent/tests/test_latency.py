from aura_agent.latency import format_latency


def test_formats_all_stages():
    line = format_latency(
        {"end_of_turn_delay": 0.31},
        {"e2e_latency": 1.2, "llm_node_ttft": 0.45, "tts_node_ttfb": 0.28},
    )
    assert line == (
        "reply latency: total=1.20s | turn_detection=0.31s | llm_first_token=0.45s | tts_first_audio=0.28s"
    )


def test_missing_values_show_n_a():
    line = format_latency(None, {"e2e_latency": 0.9})
    assert "turn_detection=n/a" in line
    assert "llm_first_token=n/a" in line


def test_reply_without_total_is_skipped():
    assert format_latency({}, {"llm_node_ttft": 0.4}) is None
