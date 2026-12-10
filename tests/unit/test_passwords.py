import pytest

from app.auth.passwords import hash_password, needs_rehash, verify_password


def test_hash_is_argon2id_and_salted() -> None:
    first, second = hash_password("correct horse"), hash_password("correct horse")
    assert first.startswith("$argon2id$")
    assert "correct horse" not in first
    assert first != second  # a random salt per hash


def test_verify_accepts_only_the_right_password() -> None:
    password_hash = hash_password("correct horse")
    assert verify_password(password_hash, "correct horse")
    assert not verify_password(password_hash, "correct horsE")
    assert not verify_password(password_hash, "")


@pytest.mark.parametrize("bad_hash", ["", "not-a-hash", "$argon2id$v=19$m=1,t=1,p=1$xx$yy"])
def test_verify_never_raises_on_a_malformed_hash(bad_hash: str) -> None:
    assert not verify_password(bad_hash, "anything")


def test_current_hashes_do_not_need_rehash() -> None:
    assert not needs_rehash(hash_password("x"))
    assert needs_rehash("$argon2id$v=19$m=1024,t=1,p=1$c29tZXNhbHQ$aGFzaGhhc2hoYXNo")
