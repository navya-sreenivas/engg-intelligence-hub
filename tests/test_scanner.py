from app.services.repo_scanner import is_secret, scan_repository


def test_scanner_skips_secrets_and_generated_dirs(tmp_path):
    (tmp_path / "a.py").write_text("def f():\n    return 1\n")
    (tmp_path / ".env").write_text("KEY=secret")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.js").write_text("var a = 1;")
    (tmp_path / "broken.py").write_text("def (:\n")
    chunks, stats = scan_repository(tmp_path)
    paths = {c.file_path for c in chunks}
    assert paths == {"a.py", "broken.py"}  # broken file falls back to text chunks
    assert is_secret(".env") and not is_secret(".env.example")
