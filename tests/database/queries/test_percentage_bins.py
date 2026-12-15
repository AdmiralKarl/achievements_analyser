from achievements_analyser.database.queries.percentage_bins import BIN_COUNT, bin_counts


def test_rows_of_the_same_bin_add_up() -> None:
    counts = bin_counts([(3, 2), (999, 1), (3, 4)])

    assert len(counts) == BIN_COUNT
    assert {index: count for index, count in enumerate(counts) if count} == {3: 6, 999: 1}
