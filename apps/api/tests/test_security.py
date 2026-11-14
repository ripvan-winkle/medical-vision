from medical_vision_api.identity import hash_password, verify_password


def test_password_hash_is_salted_and_rejects_wrong_password():
    first = hash_password("temporary-password")
    second = hash_password("temporary-password")
    assert first != second
    assert "temporary-password" not in first
    assert verify_password("temporary-password", first)
    assert not verify_password("incorrect-password", first)
    assert not verify_password("anything", "malformed")
