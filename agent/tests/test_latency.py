from aura_agent.latency import CallStats, format_latency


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


def test_call_summary_reports_median_worst_and_extra_requests():
    stats = CallStats(reply_latencies=[1.0, 3.0, 2.0, 10.0], llm_requests=6, llm_cancelled=2)
    assert stats.summary() == (
        "call summary: replies=4 | median_latency=2.50s | worst_latency=10.00s"
        " | llm_requests=6 (2 extra, 2 cancelled)"
    )


def test_call_summary_with_no_replies():
    assert CallStats(llm_requests=1).summary() == "call summary: no replies | llm_requests=1"