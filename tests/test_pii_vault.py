from rag_tribunal.shield.pii_vault import LocalPIIVault


def test_tokenize_masks_uae_and_india_identifiers():
    vault = LocalPIIVault()
    raw = (
        "Vendor Al Noor LLC TRN 100123456700003 "
        "IBAN AE070331234567890123456 email cfo@alnoor.ae"
    )
    sanitized, audit = vault.tokenize(raw, custom_entities=["Al Noor LLC"])

    assert "Al Noor LLC" not in sanitized
    assert "100123456700003" not in sanitized
    assert "AE070331234567890123456" not in sanitized
    assert "cfo@alnoor.ae" not in sanitized
    assert audit.token_count == 4
    assert vault.detokenize(sanitized, allow_reveal=False) == sanitized
    assert vault.detokenize(sanitized, allow_reveal=True) == raw