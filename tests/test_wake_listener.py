import time
import pytest
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import wake_listener


def test_single_clap_no_trigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    assert d.process_chunk(rms=0.5, now=0.0) is False


def test_double_clap_triggers():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    assert d.process_chunk(rms=0.5, now=0.0) is False   # first clap
    assert d.process_chunk(rms=0.5, now=0.8) is True    # second clap within window


def test_clap_too_slow_no_trigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)   # first clap
    assert d.process_chunk(rms=0.5, now=2.0) is False   # second clap too late (>1.5s)


def test_below_threshold_no_trigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)
    assert d.process_chunk(rms=0.05, now=0.5) is False  # second not loud enough


def test_debounce_prevents_immediate_retrigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)
    d.process_chunk(rms=0.5, now=0.5)   # triggers
    # Claps within debounce window should not trigger again
    d.process_chunk(rms=0.5, now=1.0)
    assert d.process_chunk(rms=0.5, now=1.5) is False


def test_reset_debounce_allows_retrigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)
    d.process_chunk(rms=0.5, now=0.5)  # triggers, sets debounce
    d.reset_debounce()
    d.process_chunk(rms=0.5, now=1.0)
    assert d.process_chunk(rms=0.5, now=1.8) is True


def test_late_clap_becomes_new_first_clap():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)   # first clap
    d.process_chunk(rms=0.5, now=2.0)   # too late — window expired, becomes new first
    assert d.process_chunk(rms=0.5, now=3.0) is True  # valid pair off the "late" clap
