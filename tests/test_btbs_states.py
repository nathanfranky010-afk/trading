"""Simulations states come from the stored status, the error code, and the fill count."""

from app.api.btbs_page import run_state


def test_states_follow_the_stored_run() -> None:
    assert run_state("completed", None, 2) is None
    assert run_state("completed", None, 0) == ("completed_no_trades", "The run finished and stored no fill.")
    assert run_state("failed", "no_strategy_checkpoint", 0)[0] == "insufficient_data"
    assert run_state("failed", "missing_block, missing_spot", 0)[0] == "insufficient_data"
    assert run_state("failed", "no_lifecycle:4", 0)[0] == "insufficient_data"
    assert run_state("failed", "quote_fetch_failed", 0)[0] == "failed"
    assert run_state("failed", "simulation_error", 0)[0] == "failed"
    assert run_state("failed", None, 0) == ("failed", "The run failed without a recorded reason.")
