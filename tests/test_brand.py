from app.core import brand


def test_ed_is_bold_in_the_name_and_addresses_are_left_alone():
    assert brand.html("by Edtonic.") == f"by {brand.HTML}."
    assert brand.markdown("Edtonic (edtonic.com)") == "**Ed**tonic (edtonic.com)"
    assert brand.html("privacy@edtonic.com api.edtonic.com") == "privacy@edtonic.com api.edtonic.com"
