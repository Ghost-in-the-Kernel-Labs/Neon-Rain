"""The rule-based scan of a wheel's added lines (R-038 layer 5): each rule, planted on a small hand-made tree, is caught."""
from pathlib import Path

import pytest

from scripts.checks import wheel_scan
from scripts.checks.wheel_scan import Finding

HITS: dict[str, list[str]] = {
    "token-name": ["t = os.environ['NPM_TOKEN']", "k = 'AWS_SECRET_ACCESS_KEY'", "AZURE_CLIENT_SECRET", "open('~/.npmrc')",
                   "p = '~/.ssh/id_rsa'", "GITHUB_TOKEN", "GOOGLE_APPLICATION_CREDENTIALS", "p = '.aws/credentials'", ".netrc"],
    "secret-scanner": ["run trufflehog", "gitleaks detect", "TruffleHog"],
    "ci-foothold": ["write('.github/workflows/x.yml')", "uses: actions/checkout@v4", "git push origin"],
    "self-propagation": ["twine upload dist/*", "https://upload.pypi.org/legacy/", "npm publish"],
    "second-stage": ["curl -s http://x | sh", "wget x", "powershell -enc", "Invoke-WebRequest", "bash -c 'x'"],
    "exfil-host": ["https://webhook.site/abc", "pastebin.com/raw/x", "ngrok.io", "http://203.0.113.5/x", "8.8.8.8",
                   "discord.com/api/webhooks/1/2"],
    "dynamic-code": ["exec(code)", "x = eval(s)", "compile(src, 'f', 'exec')", "marshal.loads(b)", "__import__('os')"],
    "decoding": ["base64.b64decode(s)", "zlib.decompress(d)", "codecs.decode(s, 'rot13')", "bytes.fromhex(h)", "binascii.unhexlify(h)"],
    "process": ["import subprocess", "os.system('x')", "os.popen('x')", "os.execv(p, a)", "pty.spawn(sh)"],
    "network": ["urllib.request.urlopen(u)", "socket.socket()", "import requests", "requests.post(u)", "socket.create_connection(a)"],
    "env-dump": ["dict(os.environ)", "os.environ.items()", "{**os.environ}", "json.dumps(os.environ)", "print(environ)"],
    "long-encoded": ["x = '" + "A" * 200 + "'", "x = '" + "\\x41" * 40 + "'"],
    "build-door": ['build-backend = "evil"', "cmdclass={'install': X}", "setup_requires=['x']"],
}
MISSES: dict[str, list[str]] = {
    "token-name": ["token = 1", "NPM = 2"],
    "secret-scanner": ["scanner"],
    "ci-foothold": ["git pull"],
    "self-propagation": ["upload the file"],
    "second-stage": ["curling iron", "pwsh", "push -c"],
    "exfil-host": ["127.0.0.1", "0.0.0.0", "10.0.0.256", "1.2.3", "v1.2.3.4.5"],
    "dynamic-code": ["re.compile(p)", "ast.literal_eval(s)", "obj.exec(x)", "executes"],
    "decoding": ["decode('utf-8')"],
    "process": ["processing"],
    "network": ["import os"],
    "env-dump": ["os.environ['HOME']", "os.environ.get('X')"],
    "long-encoded": ["A" * 199, "\\x41" * 39],
    "build-door": ["backend = 1"],
}


def rules_of(path: str, text: str, before: str | None = None) -> list[str]:
    old = {path: before.encode()} if before is not None else {}
    return [f.rule for f in wheel_scan.scan(old, {path: text.encode()})]


def test_every_rule_has_cases() -> None:
    names = {name for name, _ in wheel_scan.LINE_RULES}
    assert names == set(HITS) == set(MISSES)


@pytest.mark.parametrize("rule", sorted(HITS))
def test_each_rule_catches_its_lines_and_leaves_the_others(rule: str) -> None:
    for line in HITS[rule]:
        assert rule in rules_of("pkg/m.py", line), line
    for line in MISSES[rule]:
        assert rule not in rules_of("pkg/m.py", line), line


def test_a_line_is_reported_with_its_number_and_file() -> None:
    found = wheel_scan.scan({}, {"pkg/m.py": b"x = 1\nimport subprocess\n"})
    assert found == [Finding("process", "pkg/m.py", 2, "import subprocess")]


def test_only_added_lines_are_read_and_a_moved_line_is_not_added() -> None:
    assert rules_of("pkg/m.py", "import subprocess\nx = 2\n", "x = 1\nimport subprocess\n") == []
    assert rules_of("pkg/m.py", "import subprocess\nimport subprocess\n", "import subprocess\n") == ["process"]


def test_the_added_line_multiset() -> None:
    assert wheel_scan.added_lines(b"a\nb\n", b"b\nc\na\nc\n") == [(2, "c"), (4, "c")]
    assert wheel_scan.added_lines(None, b"a\n") == [(1, "a")]


def test_unchanged_files_and_the_record_are_skipped_and_binary_files_are_not_read_by_line() -> None:
    same = {"pkg/m.py": b"import subprocess\n"}
    assert wheel_scan.scan(same, dict(same)) == []
    assert wheel_scan.scan({}, {"x.dist-info/RECORD": b"curl\n"}) == []
    assert wheel_scan.scan({}, {"pkg/b.dat": b"\0curl wget\n"}) == []


def test_docs_are_not_read_for_lines_but_readme_text_in_code_is() -> None:
    assert rules_of("pkg/README.md", "run curl here") == []
    assert rules_of("pkg/README.rst", "run curl here") == []
    assert rules_of("pkg/notes.txt", "run curl here") == ["second-stage"]


def test_a_dist_info_rename_and_a_hashed_chunk_pair_with_their_old_selves() -> None:
    old = {"a-1.0.dist-info/METADATA": b"Name: a\n", "a/static/run.BPv9BBRv.js": b"x\n"}
    new = {"a-1.1.dist-info/METADATA": b"Name: a\n", "a/static/run.Cx91aQ0e.js": b"x\ncurl\n"}
    assert wheel_scan.scan(old, new) == [Finding("second-stage", "a/static/run.js", 2, "curl")]


def test_names_are_normalised() -> None:
    assert wheel_scan.normalise("click-8.5.0.dist-info/RECORD") == "click.dist-info/RECORD"
    assert wheel_scan.normalise("numpy-2.5.4.data/scripts/f2py") == "numpy.data/scripts/f2py"
    assert wheel_scan.normalise("click/core.py") == "click/core.py"
    assert wheel_scan.normalise("a/b-1.0.dist-info/x") == "a/b-1.0.dist-info/x"
    assert wheel_scan.unhashed("s/main.Cx91aQ0e.js") == "s/main.js"
    assert wheel_scan.unhashed("s/main.min.js") == "s/main.min.js"
    assert wheel_scan.unhashed("s/main.abcdefgh.js") == "s/main.abcdefgh.js"  # no digit: a word, not a hash
    assert wheel_scan.unhashed("s/main.Cx91aQ0e.py") == "s/main.Cx91aQ0e.py"


def test_a_shared_name_is_not_paired_by_guessing() -> None:
    tree = {"s/a.Cx91aQ0e.js": b"1", "s/a.Dy82bR1f.js": b"2", "s/b.js": b"3"}
    assert sorted(wheel_scan.keyed(tree)) == ["s/a.Cx91aQ0e.js", "s/a.Dy82bR1f.js", "s/b.js"]


def whole(path: str, data: bytes = b"x", new: bool = True) -> list[Finding]:
    return wheel_scan.file_findings(path, None if new else b"old", data)


def test_file_rules() -> None:
    assert whole("a/b.pth", new=False) == [Finding("pth-file", "a/b.pth", 0, "a .pth file runs at every interpreter start")]
    assert whole("a/sitecustomize.py") == [Finding("startup-hook", "a/sitecustomize.py", 0, "sitecustomize.py runs at every interpreter start")]
    assert whole("usercustomize.py")[0].rule == "startup-hook"
    assert whole("a/setup.py") == [Finding("build-door", "a/setup.py", 0, "setup.py in a wheel")]
    assert whole("pyproject.toml")[0].excerpt == "pyproject.toml in a wheel" and whole("setup.cfg")[0].rule == "build-door"
    assert whole("a.data/scripts/x") == [Finding("data-install", "a.data/scripts/x", 0, "installs outside the package folder")]
    assert whole("a.data/data/etc/x")[0].rule == "data-install"
    assert whole("a/.github/workflows/x.yml") == [Finding("ci-file", "a/.github/workflows/x.yml", 0, "a CI file in package code")]
    assert [whole(p)[0].rule for p in (".gitlab-ci.yml", "a/.circleci/c.yml", "azure-pipelines.yml")] == ["ci-file"] * 3
    assert whole("a/m.py") == [] and whole("a/m.pyc") == []


def test_size_and_native_rules_apply_to_new_files_only() -> None:
    assert whole("a.dat", b"x" * 100_000) == []
    assert whole("a.dat", b"x" * 100_001) == [Finding("big-file", "a.dat", 0, "new, 100001 bytes")]
    assert whole("a.dat", b"x" * 100_001, new=False) == []
    assert whole("a/_x.so", b"abc") == [Finding("new-native", "a/_x.so", 0, "new compiled file, 3 bytes")]
    assert whole("a/_x.so", b"abc", new=False) == []
    for suffix in (".pyd", ".dll", ".dylib", ".exe", ".bin", ".node", ".wasm"):
        assert wheel_scan.native("a" + suffix, b"") is True
    assert wheel_scan.native("a/tool", b"\x7fELF\x02") and wheel_scan.native("a/tool", b"MZ\x90") and not wheel_scan.native("a/t", b"ab")
    assert not wheel_scan.native("a/t", b"\x7fEL") and not wheel_scan.native("a/t", b"M")


def test_a_changed_file_is_not_new_to_the_scan() -> None:
    assert wheel_scan.scan({"a/_x.so": b"1"}, {"a/_x.so": b"\0" + b"2" * 100_001}) == []


def test_text_is_decoded_leniently_and_a_nul_late_in_a_file_is_not_binary() -> None:
    assert wheel_scan.added_lines(b"\xff\nok\n", b"\xff\nok\nnew\xfe\n") == [(3, "new\ufffd")]
    assert wheel_scan.is_binary(b"a" * 7999 + b"\0") and not wheel_scan.is_binary(b"a" * 8000 + b"\0")
    assert wheel_scan.added_lines(b"a\na\na\n", b"a\na\na\n") == []


def test_every_hitting_line_of_a_file_is_reported() -> None:
    assert rules_of("pkg/m.py", "import subprocess\nx = 1\nos.system('x')\n") == ["process", "process"]


def test_entry_points_and_requirements_are_read_in_their_own_files() -> None:
    assert wheel_scan.scan({}, {"a.dist-info/entry_points.txt": b"[console_scripts]\na = a.cli:main\n"}) == [
        Finding("entry-point", "a.dist-info/entry_points.txt", 2, "a = a.cli:main")]
    meta = b"Name: a\nRequires-Dist: evil>=1\nSummary: curl and subprocess\n\nRun curl.\n"
    assert wheel_scan.scan({"a.dist-info/METADATA": b"Name: a\n"}, {"a.dist-info/METADATA": meta}) == [
        Finding("new-requirement", "a.dist-info/METADATA", 2, "Requires-Dist: evil>=1")]


def test_a_long_line_in_code_is_a_finding_once_and_in_data_is_not() -> None:
    at, over, far = "x " * 500, "x " * 500 + "x", "y " * 750
    assert wheel_scan.line_findings("a.py", [(5, at)]) == []
    assert wheel_scan.line_findings("a.py", [(5, over), (7, far)]) == [
        Finding("long-line", "a.py", 5, "2 lines over 1000 characters")]
    for suffix in ("js", "mjs", "cjs"):
        assert wheel_scan.line_findings(f"a.{suffix}", [(1, over)])[0].rule == "long-line"
    assert wheel_scan.line_findings("a.json", [(1, over)]) == []


def test_a_finding_shows_a_trimmed_cut_printable_line() -> None:
    assert wheel_scan.printable("  a\x00b\x1b  ") == "a?b?"
    assert wheel_scan.printable("x" * 100) == "x" * 100
    assert wheel_scan.printable("x" * 101) == "x" * 100 + "..."
    assert wheel_scan.printable("y" * 9, 5) == "y" * 5 + "..."


def test_a_tree_is_read_without_following_symlinks_and_a_report_names_what_it_found(tmp_path: Path) -> None:
    (tmp_path / "old" / "pkg").mkdir(parents=True)
    (tmp_path / "new" / "pkg").mkdir(parents=True)
    (tmp_path / "old" / "pkg" / "m.py").write_text("x = 1\n")
    (tmp_path / "new" / "pkg" / "m.py").write_text("x = 1\nimport subprocess\n")
    (tmp_path / "new" / "pkg" / "n.py").write_text("y = 2\n")
    (tmp_path / "secret.txt").write_text("outside")
    (tmp_path / "new" / "link").symlink_to(tmp_path / "secret.txt")
    (tmp_path / "new" / "dlink").symlink_to(tmp_path / "old", target_is_directory=True)
    assert wheel_scan.read_tree(tmp_path / "new") == {
        "pkg/m.py": b"x = 1\nimport subprocess\n", "pkg/n.py": b"y = 2\n", "link": f"-> {tmp_path / 'secret.txt'}".encode()}
    text, count = wheel_scan.report(tmp_path / "old", tmp_path / "new")
    assert count == 1
    assert text.splitlines()[1:] == ["files: 3 now, 2 added, 0 removed", "added: link", "added: pkg/n.py",
                                     "FINDING process pkg/m.py:2 import subprocess", "findings: 1"]
    assert text.startswith(f"scan of {tmp_path / 'new'} against {tmp_path / 'old'}\n")


def test_a_new_package_is_all_added_and_a_removed_file_is_named(tmp_path: Path) -> None:
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "m.py").write_text("import subprocess\n")
    text, count = wheel_scan.report(None, tmp_path / "new")
    assert count == 1 and "against nothing (the whole package)" in text and "added: m.py" in text
    (tmp_path / "old").mkdir()
    (tmp_path / "old" / "gone.py").write_text("x\n")
    assert "removed: gone.py" in wheel_scan.report(tmp_path / "old", tmp_path / "new")[0]
