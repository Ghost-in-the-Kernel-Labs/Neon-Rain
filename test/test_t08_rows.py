"""Fast pins of T-08's rows (`t08.coordinates`, R-057 (5)) on the small synthetic market of test/t08_small.py: who
is a row, the position share, the multiple without a USD price, the window's end, the columns an empty metric keeps.
Split from test/test_t08_pins.py so the two run side by side in the fast loop (R-060)."""
import polars as pl
import pytest
from t08_small import GROUPS, SPANS, small_run

from neonrain.tokenharness import targets as tg
from scripts.checks import t08
from scripts.checks import t08_synthetic as ts


@pytest.fixture(scope="module")
def ran() -> tuple[t08.Inputs, t08.Run]:
    return small_run()


@pytest.fixture(scope="module")
def labelled(ran: tuple[t08.Inputs, t08.Run]) -> tg.Labels:
    return tg.labels(ran[0].market, ts.SYNTHETIC_TARGET)


def coordinates(inputs: t08.Inputs, labels: tg.Labels) -> pl.DataFrame:
    return t08.coordinates(inputs, labels, ts.SYNTHETIC_TARGET.H)[0]


@pytest.fixture(scope="module")
def every_row(ran: tuple[t08.Inputs, t08.Run], labelled: tg.Labels) -> pl.DataFrame:
    """The unpatched rows of the whole run, computed once: four tests read them before patching anything (J-140)."""
    return coordinates(ran[0], labelled)


def test_coordinates_skip_holders_who_are_no_entry(ran: tuple[t08.Inputs, t08.Run], labelled: tg.Labels,
                                                   every_row: pl.DataFrame) -> None:
    inputs, _ = ran
    half = inputs.entries.filter(pl.col("capped"))  # every other entry: the rest are holders, not sampled
    rows = coordinates(inputs._replace(entries=half), labelled)
    every = every_row
    kept = every.join(half.select("chain", "launch_id", "holder_id"), on=["chain", "launch_id", "holder_id"])
    assert 0 < rows.height < every.height and rows.equals(kept.select(rows.columns))


class Ledgers:
    """A stand-in for `Ledger`: counts the ledgers built and the names asked, and hands every holder `held`."""

    def __init__(self, balance: float | None, held: float) -> None:
        self.built, self.where, self.balance, self.held = 0, set(), balance, held

    def __call__(self, rows: object) -> "Ledgers":
        self.built += 1
        return self

    def at(self, t: int, labels: object, where: str) -> object:
        from types import SimpleNamespace
        self.where.add(where)
        balances = {} if self.balance is None else _Every(self.balance)
        return SimpleNamespace(balances=balances, held=self.held)


class _Every(dict):
    def __init__(self, value: float) -> None:
        super().__init__()
        self.value = value

    def get(self, key: object, default: object = None) -> object:
        return self.value


@pytest.mark.parametrize(("balance", "held", "share"), [(0.25, 0.5, 0.5), (None, 2.0, 0.0), (0.25, 0.0, 0.0)])
def test_the_position_share_reads_one_ledger_a_launch(monkeypatch: pytest.MonkeyPatch, ran: tuple[t08.Inputs, t08.Run],
                                                      labelled: tg.Labels, balance: float | None, held: float,
                                                      share: float) -> None:
    inputs, _ = ran
    fake = Ledgers(balance, held)
    monkeypatch.setattr(t08, "Ledger", fake)
    rows = coordinates(inputs, labelled)
    launches = rows.select("chain", "launch_id").unique()
    assert fake.built == launches.height  # rows come launch by launch: one ledger each
    assert fake.where == {f"{c}:{ln}" for c, ln in launches.iter_rows()}
    assert set(rows["share"].to_list()) == {share}


def test_without_a_usd_price_the_multiple_is_null(monkeypatch: pytest.MonkeyPatch, ran: tuple[t08.Inputs, t08.Run],
                                                  labelled: tg.Labels) -> None:
    from neonrain.tokenharness import price as px
    monkeypatch.setattr(px, "active_usd", lambda launch, series, t: None)
    rows = coordinates(ran[0], labelled)
    assert rows.height > 0 and rows["multiple"].null_count() == rows.height


def test_a_launch_ending_exactly_at_t_plus_h_ends_in_the_window(monkeypatch: pytest.MonkeyPatch,
                                                                 ran: tuple[t08.Inputs, t08.Run],
                                                                 labelled: tg.Labels, every_row: pl.DataFrame) -> None:
    from neonrain.tokenharness import price as px
    inputs = ran[0]
    rows = every_row
    c, ln, last = rows.group_by("chain", "launch_id").agg(pl.col("t").max()).sort("chain", "launch_id").row(0)
    real = px.launches
    monkeypatch.setattr(px, "launches", lambda market: [x._replace(end=last + ts.SYNTHETIC_TARGET.H)
                                                         if (x.chain, x.launch_id) == (c, ln) else x for x in real(market)])
    moved = coordinates(inputs, labelled).filter((pl.col("chain") == c) & (pl.col("launch_id") == ln))
    assert moved.filter(pl.col("t") == last)["ends_in_window"].to_list() != []
    assert moved.filter(pl.col("t") == last)["ends_in_window"].all()


def test_a_metric_no_row_reaches_keeps_the_rows_columns(monkeypatch: pytest.MonkeyPatch,
                                                         ran: tuple[t08.Inputs, t08.Run]) -> None:
    inputs, found = ran
    monkeypatch.setattr(t08, "statistic", lambda test, p, capped: (None, []))
    empty = t08.run(inputs, ts.SYNTHETIC_TARGET, SPANS, groups=GROUPS)
    assert all(frame.height == 0 and frame.schema == found.scored["LSS_holder_own"].schema
               for frame in empty.scored.values())


def test_a_holders_cells_before_its_first_buy_here_are_not_rows(monkeypatch: pytest.MonkeyPatch,
                                                                 ran: tuple[t08.Inputs, t08.Run],
                                                                 labelled: tg.Labels, every_row: pl.DataFrame) -> None:
    inputs = ran[0]
    every = every_row
    key = every.select("chain", "launch_id", "holder_id").row(0)
    cells = every.filter((pl.col("chain") == key[0]) & (pl.col("launch_id") == key[1]) & (pl.col("holder_id") == key[2]))
    later = int(cells["t"].sort()[1])  # its first buy moved after its first cell (a transfer in, then a buy)
    real = t08.first_buys
    monkeypatch.setattr(t08, "first_buys", lambda swaps: {**real(swaps), key: (later, 0, 0)})
    moved = coordinates(inputs, labelled).filter(
        (pl.col("chain") == key[0]) & (pl.col("launch_id") == key[1]) & (pl.col("holder_id") == key[2]))
    assert moved.height == cells.height - 1 and moved["t"].min() == later


def test_twelve_holder_cells_are_rows_not_columns(ran: tuple[t08.Inputs, t08.Run], labelled: tg.Labels,
                                                  every_row: pl.DataFrame) -> None:
    inputs = ran[0]
    counts = every_row.group_by("chain", "launch_id", "holder_id").len().sort(
        "len", "chain", "launch_id", "holder_id")
    chosen, total = [], 0
    for c, ln, h, n in counts.iter_rows():
        if total + n <= 12:
            chosen.append((c, ln, h))
            total += n
    assert total == 12
    few = inputs.entries.join(pl.DataFrame(chosen, schema=["chain", "launch_id", "holder_id"], orient="row"),
                              on=["chain", "launch_id", "holder_id"], how="semi")
    rows = coordinates(inputs._replace(entries=few), labelled)
    assert rows.height == 12 == rows.width and rows.schema["holder_id"] == pl.String
