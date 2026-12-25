"""Exhaustive unit tests for backend/security.py."""

from __future__ import annotations

import hashlib
import threading
import time
from unittest.mock import patch

import pytest

from backend.security import (
    SCRYPT_DKLEN,
    SCRYPT_N,
    SCRYPT_P,
    SCRYPT_R,
    SlidingWindowRateLimiter,
    generate_session_token,
    hash_password,
    hash_session_token,
    sanitize_csv_cell,
    verify_password,
)


class TestPasswordHashing:
    def test_hash_format_and_salted_uniqueness(self) -> None:
        h1 = hash_password("Sourdough!2026")
        h2 = hash_password("Sourdough!2026")
        assert h1 != h2, "Two hashes of the same password must use distinct salts."
        parts = h1.split("$")
        assert len(parts) == 6
        assert parts[0] == "scrypt"
        assert int(parts[1]) == SCRYPT_N
        assert int(parts[2]) == SCRYPT_R
        assert int(parts[3]) == SCRYPT_P
        assert len(parts[4]) > 0
        assert len(parts[5]) > 0

    def test_round_trip_ascii_unicode_and_boundary_lengths(self) -> None:
        for pw in ("12345678", "P@ssw0rd!Chef", "café-crème-🥐-2026", "a" * 256):
            stored = hash_password(pw)
            assert verify_password(pw, stored) is True
            assert verify_password(pw + "x", stored) is False
            assert verify_password(pw.upper() if pw != pw.upper() else pw + "!", stored) is False

    @pytest.mark.parametrize("bad_pw", ["", "1", "1234567", "short"])
    def test_hash_password_rejects_short_or_empty(self, bad_pw: str) -> None:
        with pytest.raises(ValueError, match="at least 8"):
            hash_password(bad_pw)

    def test_verify_password_rejects_empty_inputs(self) -> None:
        valid_hash = hash_password("ValidPass123!")
        assert verify_password("", valid_hash) is False
        assert verify_password("ValidPass123!", "") is False
        assert verify_password("", "") is False

    @pytest.mark.parametrize(
        "malformed",
        [
            "not-a-hash",
            "bcrypt$12$abc$def",
            "scrypt$16384$8$1$onlyfive",
            "scrypt$notanint$8$1$AAAA$BBBB",
            "scrypt$16384$8$1$!!!notb64!!!$BBBB",
            "scrypt$0$8$1$AAAAAAAAAAAAAAAAAAAAAA==$BBBB",
            "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA==$not-valid-base64!!!",
            f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}$" + "AA==" + "$" + "A" * (SCRYPT_DKLEN * 2),
        ],
    )
    def test_verify_password_returns_false_for_malformed_hashes(self, malformed: str) -> None:
        assert verify_password("ValidPass123!", malformed) is False

    def test_verify_password_detects_single_char_tamper(self) -> None:
        stored = hash_password("KitchenPrep!9")
        last_char = "A" if stored[-1] != "A" else "B"
        tampered = stored[:-1] + last_char
        assert verify_password("KitchenPrep!9", tampered) is False


class TestSessionTokens:
    def test_generate_session_token_uniqueness_and_entropy(self) -> None:
        tokens = {generate_session_token() for _ in range(100)}
        assert len(tokens) == 100
        for tok in tokens:
            assert isinstance(tok, str)
            assert len(tok) >= 40

    def test_hash_session_token_deterministic_sha256_hex(self) -> None:
        raw = generate_session_token()
        digest = hash_session_token(raw)
        assert digest == hashlib.sha256(raw.encode("utf-8")).hexdigest()
        assert hash_session_token(raw) == digest
        assert len(digest) == 64
        assert digest != raw
        assert hash_session_token("") == hashlib.sha256(b"").hexdigest()


class TestSanitizeCsvCell:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("=SUM(A1:A2)", "'=SUM(A1:A2)"),
            ("=1+1", "'=1+1"),
            ("+1234567890", "'+1234567890"),
            ("-100", "'-100"),
            ("@SUM(1+1)*cmd|' /C calc'!A0", "'@SUM(1+1)*cmd|' /C calc'!A0"),
            ("\t=cmd", "'\t=cmd"),
            ("\r=cmd", "'\r=cmd"),
            ("=", "'="),
            ("+", "'+"),
            ("-", "'-"),
            ("@", "'@"),
            ("\t", "'\t"),
            ("\r", "'\r"),
        ],
    )
    def test_neutralizes_dangerous_leading_characters(self, raw: str, expected: str) -> None:
        assert sanitize_csv_cell(raw) == expected

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, ""),
            ("", ""),
            ("Heirloom Tomatoes", "Heirloom Tomatoes"),
            ("PO-20261224-AB12CD", "PO-20261224-AB12CD"),
            ("2+2=4", "2+2=4"),  # Not at index 0 -> preserved
            ("email@example.com", "email@example.com"),
            (0, "0"),
            (42, "42"),
            (3.14, "3.14"),
            (-7, "'-7"),
            (True, "True"),
            ("Crème brûlée 🥐🔥", "Crème brûlée 🥐🔥"),
        ],
    )
    def test_normal_values_numbers_none_and_unicode(self, raw: object, expected: str) -> None:
        assert sanitize_csv_cell(raw) == expected

    def test_newline_leading_cell_current_behavior_documented(self) -> None:
        # Documents exact current behavior: '\n' is NOT in the neutralized prefix tuple.
        # Reported as a hardening note in function-tester handoff.
        result = sanitize_csv_cell("\n=SUM(A1)")
        assert result == "\n=SUM(A1)"


class TestSlidingWindowRateLimiter:
    def test_allows_up_to_max_then_blocks_with_retry_after(self) -> None:
        limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60)
        with patch("backend.security.time.monotonic", side_effect=[100.0, 101.0, 102.0, 103.0]):
            assert limiter.check("login:1.2.3.4") == (True, 0)
            assert limiter.check("login:1.2.3.4") == (True, 0)
            assert limiter.check("login:1.2.3.4") == (True, 0)
            allowed, retry_after = limiter.check("login:1.2.3.4")
            assert allowed is False
            assert retry_after == 58

    def test_allows_again_after_window_expires(self) -> None:
        limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=10)
        with patch("backend.security.time.monotonic", side_effect=[10.0, 15.0, 20.0]):
            assert limiter.check("k")[0] is True
            assert limiter.check("k")[0] is False
            # At t=20.0, cutoff=10.0, hit at 10.0 is pruned (`<= cutoff`).
            assert limiter.check("k") == (True, 0)

    def test_key_isolation_and_reset(self) -> None:
        limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        assert limiter.check("a")[0] is True
        assert limiter.check("a")[0] is False
        assert limiter.check("b")[0] is True
        limiter.reset()
        assert limiter.check("a")[0] is True

    def test_thread_safe_under_concurrent_checks(self) -> None:
        limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)
        results: list[bool] = []
        lock = threading.Lock()

        def worker() -> None:
            allowed, _ = limiter.check("shared")
            with lock:
                results.append(allowed)

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert results.count(True) == 5
        assert results.count(False) == 15
