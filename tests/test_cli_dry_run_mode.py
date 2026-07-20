"""CLI mode routing for Native Dry Run."""

from argparse import Namespace

from sigforge.cli.helpers import mode_from_args


def test_mode_from_args_shadow_dry_run():
    args = Namespace(shadow_dry_run=True, live=False, testnet=False)
    assert mode_from_args(args) == "dry_run"


def test_mode_from_args_testnet_beats_paper():
    args = Namespace(shadow_dry_run=False, live=False, testnet=True)
    assert mode_from_args(args) == "testnet"
