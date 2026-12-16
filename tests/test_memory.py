from rmc import RepairMemory


def test_beta_bernoulli_prior_and_updates() -> None:
    with RepairMemory() as memory:
        prior = memory.estimate("wrong_sign", "flip_sign")
        assert prior.attempts == 0
        assert prior.probability == 0.5

        memory.record("wrong_sign", "flip_sign", success=True)
        memory.record("wrong_sign", "flip_sign", success=True)
        memory.record("wrong_sign", "flip_sign", success=False)

        estimate = memory.estimate("wrong_sign", "flip_sign")
        assert estimate.successes == 2
        assert estimate.attempts == 3
        assert estimate.probability == 0.6
        assert estimate.variance > 0


def test_memory_persists(tmp_path) -> None:
    path = tmp_path / "rmc.sqlite"
    with RepairMemory(path) as memory:
        memory.record("missing_term", "add_term", success=True)
    with RepairMemory(path) as memory:
        assert memory.estimate("missing_term", "add_term").successes == 1
