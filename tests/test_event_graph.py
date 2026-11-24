"""Smoke tests for the event graph drawing."""

from simulation.event_graph import save_event_graph


def test_save_event_graph_writes_a_png(tmp_path):
    out_path = tmp_path / "event_graph.png"

    returned_path = save_event_graph(out_path)

    assert returned_path == out_path
    assert out_path.exists()
    assert out_path.stat().st_size > 0
