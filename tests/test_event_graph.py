"""Smoke tests for the event graph drawing."""

from simulation.event_graph import save_event_graph


def test_save_event_graph_writes_a_png(tmp_path):
    out_path = tmp_path / "event_graph.png"

    returned_path = save_event_graph(out_path)

    assert returned_path == out_path
    assert out_path.exists()
    assert out_path.stat().st_size > 0


def test_arrival_guards_and_closing_use_formal_scheduling_edges(monkeypatch):
    from unittest.mock import Mock

    from matplotlib import pyplot as plt

    from simulation import event_graph

    nodes = Mock(wraps=event_graph._event_node)
    edge = Mock(wraps=event_graph._edge)
    loop = Mock(wraps=event_graph._self_loop)
    monkeypatch.setattr(event_graph, "_event_node", nodes)
    monkeypatch.setattr(event_graph, "_edge", edge)
    monkeypatch.setattr(event_graph, "_self_loop", loop)
    fig = event_graph.build_event_graph_figure()
    try:
        locations = {call.args[2]: call.args[1] for call in nodes.call_args_list}
        run, arrival, close = (locations[name] for name in ("RUN", "ARRIVAL", "CLOSE\nARRIVALS"))
        first, = [call for call in edge.call_args_list if call.args[1:3] == (run, arrival)]
        assert first.kwargs["conditional"]
        assert "[t_candidate < T_close]" in first.kwargs["label"]
        assert loop.call_args.args[1] == arrival
        assert loop.call_args.args[2] == first.kwargs["label"]
        closing, = [call for call in edge.call_args_list if call.args[1:3] == (run, close)]
        assert not closing.kwargs["conditional"]
        assert closing.kwargs["label"] == "T_close"
        legend = fig.texts[-1].get_text()
        assert "max(T_close, T_last_exit)" in legend
        assert "leaves service and routing active" in legend
    finally:
        plt.close(fig)


def test_probability_legend_and_retest_feedback_match_baseline(monkeypatch):
    from unittest.mock import Mock

    from matplotlib import pyplot as plt

    from simulation import SimulationConfig, event_graph

    nodes = Mock(wraps=event_graph._event_node)
    edge = Mock(wraps=event_graph._edge)
    routed = Mock(wraps=event_graph._routed_edge)
    monkeypatch.setattr(event_graph, "_event_node", nodes)
    monkeypatch.setattr(event_graph, "_edge", edge)
    monkeypatch.setattr(event_graph, "_routed_edge", routed)
    fig = event_graph.build_event_graph_figure()
    try:
        legend = fig.texts[-1].get_text()
        config = SimulationConfig()
        assert f"p1 = {config.first_emissions_failure_probability:.2f} (EMI)" in legend
        assert f"p2 = {config.first_brake_suspension_failure_probability:.2f} (BRK)" in legend
        assert f"p_retest = {config.retest_failure_probability:.2f}" in legend
        assert "1 - p1 (EMI) and 1 - p2 (BRK)" in legend
        assert "FCFS" in legend
        locations = {call.args[2]: call.args[1] for call in nodes.call_args_list}
        feedback = {call.kwargs["label"]: (call.args[1][0], call.args[1][-1]) for call in routed.call_args_list}
        assert feedback == {
            "[from emissions]": (locations["END\nADJ"], locations["ARR\nEMI"]),
            "[from brake/susp.]": (locations["END\nADJ"], locations["ARR\nBRK"]),
        }
        for code, p, destination in (("EMI", "p1", "ARR\nBRK"), ("BRK", "p2", "DEPART")):
            outgoing = [call for call in edge.call_args_list if call.args[1] == locations[f"END\n{code}"]]
            assert any(call.args[2] == locations["ARR\nADJ"] and call.kwargs["label"] == f"[1st fail], {p}" for call in outgoing)
            assert any(call.args[2] == locations["REJECT"] and "p_retest" in call.kwargs["label"] for call in outgoing)
            assert any(call.args[2] == locations[destination] and call.kwargs["label"] == "[pass]" for call in outgoing)
    finally:
        plt.close(fig)
