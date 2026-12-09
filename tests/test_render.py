from maildesk.render import blank_fields, fields_in, fill, fill_subject, unknown_fields


def test_fill_replaces_fields_ignoring_case_and_spaces():
    text = "Hi {Name}, your code is { Discount Code }."
    assert fill(text, {"name": "Lina", "discount_code": "X12"}, as_html=False) == "Hi Lina, your code is X12."


def test_fallback_used_only_when_value_is_empty():
    assert fill("Dear {name|customer},", {"name": ""}, as_html=False) == "Dear customer,"
    assert fill("Dear {name|customer},", {"name": "Omar"}, as_html=False) == "Dear Omar,"
    assert fill("Dear {name|customer},", {}, as_html=False) == "Dear customer,"


def test_values_are_escaped_in_html():
    out = fill("<p>Hi {name}</p>", {"name": '<script>alert(1)</script> & "x"'}, as_html=True)
    assert "<script>" not in out
    assert "&lt;script&gt;" in out and "&amp;" in out and "&quot;" in out


def test_arabic_field_names_work():
    assert fill("مرحبا {الاسم}", {"الاسم": "سارة"}, as_html=False) == "مرحبا سارة"


def test_css_braces_are_left_alone():
    css = "<style>p, li { white-space: pre-wrap; }</style><p>{name}</p>"
    assert fill(css, {"name": "Ali"}, as_html=True) == "<style>p, li { white-space: pre-wrap; }</style><p>Ali</p>"


def test_unknown_fields_ignore_ones_with_fallback():
    texts = ["Hi {name}", "Code {code}", "Team {team|all}"]
    assert unknown_fields(texts, {"name", "email"}) == ["code"]
    assert fields_in(*texts) == {"name": False, "code": False, "team": True}


def test_blank_fields_per_person():
    assert blank_fields(["Hi {name}, {city|}"], {"name": " "}) == ["name"]


def test_subject_cannot_carry_line_breaks():
    subject = fill_subject("Offer for {name}", {"name": "Ali\r\nBcc: victim@example.com"})
    assert "\n" not in subject and "\r" not in subject
    assert subject == "Offer for Ali Bcc: victim@example.com"
