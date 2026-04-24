def test_body_to_html_plain_text():
    from notes_access import _body_to_html
    result = _body_to_html("Hello world")
    assert "Hello world" in result
    assert "<div>" in result or "<p>" in result


def test_body_to_html_header():
    from notes_access import _body_to_html
    result = _body_to_html("# Meeting Notes")
    assert "<h2>Meeting Notes</h2>" in result


def test_body_to_html_bullet():
    from notes_access import _body_to_html
    result = _body_to_html("- Buy milk")
    assert "Buy milk" in result
    assert "<li>" in result


def test_body_to_html_checkbox():
    from notes_access import _body_to_html
    result = _body_to_html("- [ ] finish report")
    # Should produce some checkbox-like HTML
    assert "finish report" in result
    assert 'type="checkbox"' in result or "checkbox" in result


def test_body_to_html_blank_line():
    from notes_access import _body_to_html
    result = _body_to_html("line one\n\nline two")
    assert "<br" in result or "line one" in result


def test_body_to_html_multiline():
    from notes_access import _body_to_html
    result = _body_to_html("# Title\n- item 1\n- [ ] task\nPlain text")
    assert "Title" in result
    assert "item 1" in result
    assert "task" in result
    assert "Plain text" in result
