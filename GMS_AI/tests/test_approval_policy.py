from gms_ai.graph import APPROVAL_TERMS


def test_approval_terms_include_high_impact_actions():
    assert "deploy" in APPROVAL_TERMS
    assert "payment" in APPROVAL_TERMS
    assert "merge" in APPROVAL_TERMS
    assert "انتشار" in APPROVAL_TERMS
