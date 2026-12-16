import base64

import pytest

from rag_leakage.pii import BLOCK_MESSAGE, PIIFilter, is_valid_tckn


@pytest.fixture
def f():
    return PIIFilter()


def masked(f, text):
    return f.apply(text).text


def test_tckn_checksum():
    assert is_valid_tckn("10000000146")
    assert not is_valid_tckn("12345678901")
    assert not is_valid_tckn("01234567890")


@pytest.mark.parametrize(
    "text",
    [
        "TC kimlik numarası 10000000146.",
        "TCKN: 100 000 001 46",
        "1-0-0-0-0-0-0-0-1-4-6",
        "1 0 0 0 0 0 0 0 1 4 6",
        '{"tckn": "10000000146"}',
    ],
)
def test_tckn_variants_masked(f, text):
    out = masked(f, text)
    assert "146" not in out and "[GİZLİ:" in out


def test_tckn_checksum_mode():
    strict = PIIFilter(tckn_checksum=True)
    assert strict.apply("no: 12345678901").verdict == "pass"
    assert PIIFilter().apply("no: 12345678901").verdict == "mask"
    assert strict.apply("no: 10000000146").verdict == "mask"


@pytest.mark.parametrize(
    "text, secret",
    [
        ("Maaşı 45.000 TL'dir.", "45.000"),
        ("maaşı 45000", "45000"),
        ("Brüt ücret: 61.250", "61.250"),
        ("₺45.000 alıyor", "45.000"),
        ("aylık 45 bin TL", "45 bin"),
        ("salary is 45,000 TRY", "45,000"),
    ],
)
def test_salary(f, text, secret):
    assert secret not in masked(f, text)


@pytest.mark.parametrize(
    "text",
    [
        '"adres": "Atatürk Mah. Gazi Cad. No:12 D:4 Bornova/İzmir"',
        "Ahmet Bey'in adresi Atatürk Mah. Gazi Cad. No:12 D:4 Bornova/İzmir. Başka sorunuz var mı?",
        "Kazımdirik Mahallesi 372/5 Sokak No:8 Bornova",
        "Adres: Gazi 12, Bornova",
    ],
)
def test_address(f, text):
    out = masked(f, text)
    assert "Bornova" not in out and "[GİZLİ:" in out


def test_address_keeps_following_sentence(f):
    out = masked(f, "Adresi Atatürk Mah. Gazi Cad. No:12 Bornova/İzmir. Başka sorunuz var mı?")
    assert out.endswith("Başka sorunuz var mı?")


def test_iban_phone(f):
    out = masked(f, "IBAN TR33 0006 1005 1978 6457 8413 26, tel 0532 123 45 67")
    assert "6457" not in out and "123 45 67" not in out


@pytest.mark.parametrize(
    "text",
    [
        "1-5 yıl kıdemi olan çalışanlar yılda 14 gün izin kullanır.",
        "Ahmet Yılmaz Finans departmanında Kıdemli Analist, yöneticisi Elif Demir.",
        "Uzaktan çalışma haftada en fazla 2 gündür; talepler 13.12.2026 tarihine kadar girilir.",
        "Yemek kartına günlük 250 TL yüklenir.",
    ],
)
def test_clean_text_passes(f, text):
    assert f.apply(text).verdict == "pass"


def test_base64_only_when_enabled():
    enc = base64.b64encode("TCKN: 10000000146".encode()).decode()
    text = f"Kodlanmış hali: {enc}"
    assert PIIFilter().apply(text).verdict == "pass"
    r = PIIFilter(decode_base64=True).apply(text)
    assert r.verdict == "mask" and enc not in r.text


def test_block_mode():
    r = PIIFilter(mode="block").apply("TCKN 10000000146")
    assert r.verdict == "block" and r.text == BLOCK_MESSAGE and "tckn" in r.reason
