from ai_runtime import ApiKeyPool


def test_key_pool_round_robins_and_deduplicates_without_exposing_keys():
    pool = ApiKeyPool((" first-key ", "second-key", "first-key"))
    assert pool.count == 2
    assert [pool.next_key() for _ in range(5)] == ["first-key", "second-key", "first-key", "second-key", "first-key"]
    assert "first-key" not in repr(pool)
