"""Black-box acceptance & regression tests for the Multiverse Collector Card (R1-R3)."""

from __future__ import annotations

import ast
import http.server
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / ".github" / "scripts" / "generate_multiverse_card.py"
DEFAULT_CONFIG_PATH = REPO_ROOT / ".github" / "multiverse-repos.json"
DEFAULT_SVG_PATH = REPO_ROOT / "assets" / "multiverse-collector.svg"
README_PATH = REPO_ROOT / "README.md"
MULTIVERSE_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "multiverse.yml"
SNAKE_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "snake.yml"

DOOMSDAY_PALETTE = (
    "#050606",
    "#1D761C",
    "#4ADE80",
    "#152416",
    "#DBD8CC",
    "#B07D37",
)

UNSELECTED_REPOS = (
    "studysense",
    "keep-awake",
    "pramaan-ai-sih26261",
    "MacGuard",
    "mfilm-ios",
    "bhavya-home-video",
    "bhavya-portfolio",
    "bhavya-vhs-portfolio",
    "bhavya-jangid-portfolio",
)


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _collect_svg_text(root: ET.Element) -> str:
    parts: list[str] = []
    for elem in root.iter():
        if elem.text:
            parts.append(elem.text)
        if elem.tail:
            parts.append(elem.tail)
    return "\n".join(parts)


def _repo_visible_tokens(repo_name: str) -> tuple[str, ...]:
    """Return acceptable rendered representations accounting for 18-char card title truncation."""
    if len(repo_name) <= 18:
        return (repo_name,)
    return (repo_name, f"{repo_name[:15]}...")


def _assert_repo_present(
    test: unittest.TestCase, svg_text: str, raw_svg: str, repo_name: str
) -> None:
    tokens = _repo_visible_tokens(repo_name)
    combined = svg_text + "\n" + raw_svg
    test.assertTrue(
        any(tok in combined for tok in tokens),
        f"Expected configured repo {repo_name!r} (tokens={tokens}) in generated SVG.",
    )


def _assert_repo_absent(
    test: unittest.TestCase, svg_text: str, raw_svg: str, repo_name: str
) -> None:
    tokens = _repo_visible_tokens(repo_name)
    for tok in tokens:
        test.assertNotIn(
            tok.lower(),
            svg_text.lower(),
            f"Unselected repo {repo_name!r} (token={tok!r}) leaked into SVG text.",
        )
        test.assertNotIn(
            tok.lower(),
            raw_svg.lower(),
            f"Unselected repo {repo_name!r} (token={tok!r}) leaked into SVG markup.",
        )


def _run_generator(
    args: list[str], env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, str(SCRIPT_PATH), *args]
    return subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


def _make_fixture_record(
    name: str,
    *,
    description: str | None = "Sample description",
    language: str | None = "Python",
    stars: int | None = 12,
    forks: int | None = 3,
    pushed_at: str | None = "2026-11-15T10:00:00Z",
    updated_at: str | None = "2026-11-16T10:00:00Z",
) -> dict[str, object]:
    record: dict[str, object] = {
        "name": name,
        "full_name": f"yoursexybhavya/{name}",
        "description": description,
        "language": language,
        "stargazers_count": stars,
        "forks_count": forks,
    }
    if pushed_at is not None:
        record["pushed_at"] = pushed_at
    if updated_at is not None:
        record["updated_at"] = updated_at
    return record


class TestSvgStructureAndSafety(unittest.TestCase):
    """Contract 1: SVG structural integrity, GitHub Camo safety, and Doomsday visuals."""

    def setUp(self) -> None:
        self.assertTrue(
            DEFAULT_SVG_PATH.is_file(),
            f"Missing generated SVG artifact: {DEFAULT_SVG_PATH}",
        )
        self.raw_svg = DEFAULT_SVG_PATH.read_text(encoding="utf-8")
        self.root = ET.fromstring(self.raw_svg)
        self.svg_text = _collect_svg_text(self.root)

    def test_root_attributes_and_dimensions(self) -> None:
        self.assertEqual(_strip_ns(self.root.tag), "svg")
        self.assertEqual(self.root.attrib.get("viewBox"), "0 0 1200 760")
        self.assertEqual(self.root.attrib.get("width"), "100%")

    def test_github_camo_safety(self) -> None:
        forbidden_tags = {"script", "foreignobject"}
        for elem in self.root.iter():
            tag = _strip_ns(elem.tag).lower()
            self.assertNotIn(
                tag,
                forbidden_tags,
                f"Forbidden SVG tag <{tag}> found in {DEFAULT_SVG_PATH}",
            )
            for attr_name, attr_val in elem.attrib.items():
                local_attr = _strip_ns(attr_name).lower()
                self.assertFalse(
                    local_attr.startswith("on"),
                    f"Forbidden inline event handler {attr_name!r} found on <{tag}>",
                )
                if tag == "image" and local_attr in {"href", "src"}:
                    self.assertFalse(
                        attr_val.strip().lower().startswith(("http://", "https://")),
                        f"Forbidden external <image> URL {attr_val!r}",
                    )

    def test_doomsday_palette_present(self) -> None:
        upper_svg = self.raw_svg.upper()
        for hex_color in DOOMSDAY_PALETTE:
            self.assertIn(
                hex_color.upper(),
                upper_svg,
                f"Missing Doomsday palette color {hex_color} in SVG",
            )

    def test_visual_elements_torus_tree_character_strands_hud(self) -> None:
        circles = [e for e in self.root.iter() if _strip_ns(e.tag) == "circle"]
        paths = [e for e in self.root.iter() if _strip_ns(e.tag) == "path"]
        styles = [e for e in self.root.iter() if _strip_ns(e.tag) == "style"]
        clip_paths = [e for e in self.root.iter() if _strip_ns(e.tag) == "clipPath"]

        # 3D dotted torus alone projects ~1,600 dots; assert generous floor.
        self.assertGreaterEqual(
            len(circles),
            400,
            f"Expected >= 400 <circle> elements for 3D dotted torus, got {len(circles)}",
        )
        # Tree roots/trunk/canopy, central character, and 3 primary strands need numerous paths.
        self.assertGreaterEqual(
            len(paths),
            15,
            f"Expected >= 15 <path> elements for tree/character/strands, got {len(paths)}",
        )
        self.assertGreaterEqual(len(styles), 1, "Expected declarative <style> block")
        self.assertIn("@keyframes", "\n".join(s.text or "" for s in styles))
        self.assertGreaterEqual(
            len(clip_paths), 1, "Expected <clipPath> overflow protection on repo cards"
        )

        # Verify key HUD & 3 primary strand markers from SPEC.md §4.1.
        normalized_text = re.sub(r"\s+", " ", self.svg_text)
        for marker in (
            "MULTIVERSE TIMELINE COLLECTOR",
            "yoursexybhavya",
            "DOOMSDAY PROTOCOL",
            "STRAND 01",
            "STRAND 02",
            "STRAND 03",
            "SOURCE: .github/multiverse-repos.json",
            "SUBSET:",
            "AGGREGATE:",
            "SYNCED:",
        ):
            self.assertIn(
                marker,
                normalized_text,
                f"Missing expected HUD/strand text {marker!r} in SVG",
            )


class TestCuratedSubsetAndGenerator(unittest.TestCase):
    """Contract 2: Curated subset exclusivity, dynamic regeneration, edge cases, and validation."""

    def test_default_svg_exclusivity(self) -> None:
        self.assertTrue(DEFAULT_CONFIG_PATH.is_file())
        self.assertTrue(DEFAULT_SVG_PATH.is_file())

        config = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
        configured = [
            entry["name"] if isinstance(entry, dict) else entry
            for entry in config["repositories"]
        ]
        self.assertGreaterEqual(len(configured), 1)
        self.assertLessEqual(len(configured), 6)

        raw_svg = DEFAULT_SVG_PATH.read_text(encoding="utf-8")
        root = ET.fromstring(raw_svg)
        svg_text = _collect_svg_text(root)

        for repo_name in configured:
            _assert_repo_present(self, svg_text, raw_svg, repo_name)

        configured_lower = {r.lower() for r in configured}
        for unselected in UNSELECTED_REPOS:
            if unselected.lower() not in configured_lower:
                _assert_repo_absent(self, svg_text, raw_svg, unselected)

    def test_swapped_three_repo_selection_with_fixture_and_determinism(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cfg_path = tmp_dir / "repos.json"
            fixture_path = tmp_dir / "fixture.json"
            out_a = tmp_dir / "out_a.svg"
            out_b = tmp_dir / "out_b.svg"

            swapped = ["MacGuard", "pramaan-ai-sih26261", "studysense"]
            cfg_path.write_text(
                json.dumps(
                    {
                        "owner": "yoursexybhavya",
                        "title": "MULTIVERSE TIMELINE COLLECTOR",
                        "repositories": [
                            {"name": "MacGuard", "strand": 1, "tag": "GUARD"},
                            {"name": "pramaan-ai-sih26261", "strand": 2, "tag": "PRAMAAN"},
                            {"name": "studysense", "strand": 3, "tag": "STUDY"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            fixture_path.write_text(
                json.dumps(
                    {
                        "MacGuard": _make_fixture_record(
                            "MacGuard",
                            description="macOS security & system guard",
                            language="Swift",
                            stars=41,
                            forks=7,
                            pushed_at="2026-10-05T12:00:00Z",
                        ),
                        "pramaan-ai-sih26261": _make_fixture_record(
                            "pramaan-ai-sih26261",
                            description="AI verification platform",
                            language="TypeScript",
                            stars=19,
                            forks=4,
                            pushed_at="2026-09-21T12:00:00Z",
                        ),
                        "studysense": _make_fixture_record(
                            "studysense",
                            description="Smart study planner",
                            language="Python",
                            stars=8,
                            forks=2,
                            pushed_at="2026-08-11T12:00:00Z",
                        ),
                    }
                ),
                encoding="utf-8",
            )

            res_a = _run_generator(
                [
                    "--config",
                    str(cfg_path),
                    "--fixture",
                    str(fixture_path),
                    "--output",
                    str(out_a),
                ]
            )
            self.assertEqual(res_a.returncode, 0, msg=res_a.stderr)
            res_b = _run_generator(
                [
                    "--config",
                    str(cfg_path),
                    "--fixture",
                    str(fixture_path),
                    "--output",
                    str(out_b),
                ]
            )
            self.assertEqual(res_b.returncode, 0, msg=res_b.stderr)

            raw_a = out_a.read_text(encoding="utf-8")
            raw_b = out_b.read_text(encoding="utf-8")
            self.assertEqual(raw_a, raw_b, "Fixture generation should be deterministic")

            root = ET.fromstring(raw_a)
            svg_text = _collect_svg_text(root)
            for repo_name in swapped:
                _assert_repo_present(self, svg_text, raw_a, repo_name)
            for old_repo in ("smriti-sathi", "google-photos-desktop-clone", "campus-room-finder"):
                _assert_repo_absent(self, svg_text, raw_a, old_repo)
            # Aggregate stars: 41 + 19 + 8 = 68, forks: 7 + 4 + 2 = 13.
            self.assertIn("68", svg_text)
            self.assertIn("13", svg_text)

    def test_one_and_two_repo_selections_render_standby_strands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            fixture_path = tmp_dir / "fixture.json"
            fixture_path.write_text(
                json.dumps(
                    {
                        "MacGuard": _make_fixture_record("MacGuard", language="Swift", stars=5, forks=1),
                        "studysense": _make_fixture_record("studysense", language="Python", stars=3, forks=0),
                    }
                ),
                encoding="utf-8",
            )

            for repos in (["MacGuard"], ["MacGuard", "studysense"]):
                cfg_path = tmp_dir / f"cfg_{len(repos)}.json"
                out_path = tmp_dir / f"out_{len(repos)}.svg"
                cfg_path.write_text(
                    json.dumps({"owner": "yoursexybhavya", "repositories": repos}),
                    encoding="utf-8",
                )
                res = _run_generator(
                    [
                        "--config",
                        str(cfg_path),
                        "--fixture",
                        str(fixture_path),
                        "--output",
                        str(out_path),
                    ]
                )
                self.assertEqual(res.returncode, 0, msg=res.stderr)
                raw = out_path.read_text(encoding="utf-8")
                root = ET.fromstring(raw)
                svg_text = _collect_svg_text(root)
                for r in repos:
                    _assert_repo_present(self, svg_text, raw, r)
                self.assertIn("STANDBY", svg_text)
                if len(repos) == 1:
                    self.assertIn("1 NODE", svg_text)
                    self.assertNotIn("1 NODES", svg_text)
                for marker in ("STRAND 01", "STRAND 02", "STRAND 03"):
                    self.assertIn(marker, svg_text)

    def test_five_repo_dual_flank_shorthand_and_strand_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cfg_path = tmp_dir / "cfg5.json"
            fixture_path = tmp_dir / "fixture5.json"
            out_path = tmp_dir / "out5.svg"

            repos_cfg = [
                "MacGuard",
                {"name": "studysense", "strand": 3, "tag": "ML-STUDY"},
                "keep-awake",
                {"name": "bhavya-portfolio", "strand": 1, "summary": "Personal portfolio site"},
                {"name": "smriti-sathi", "strand": 2},
            ]
            names = ["MacGuard", "studysense", "keep-awake", "bhavya-portfolio", "smriti-sathi"]
            cfg_path.write_text(
                json.dumps({"owner": "yoursexybhavya", "repositories": repos_cfg}),
                encoding="utf-8",
            )
            fixture_path.write_text(
                json.dumps({n: _make_fixture_record(n, stars=i + 1, forks=1) for i, n in enumerate(names)}),
                encoding="utf-8",
            )

            res = _run_generator(
                [
                    "--config",
                    str(cfg_path),
                    "--fixture",
                    str(fixture_path),
                    "--output",
                    str(out_path),
                ]
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            raw = out_path.read_text(encoding="utf-8")
            root = ET.fromstring(raw)
            svg_text = _collect_svg_text(root)
            for n in names:
                _assert_repo_present(self, svg_text, raw, n)
            self.assertIn("ML-STUDY", svg_text)
            self.assertIn("Personal portfolio site", svg_text)

            # Verify dual-flank placement: right-flank repo card coordinates (x >= 880).
            parent_map = {child: parent for parent in root.iter() for child in parent}

            def _effective_x(elem: ET.Element) -> float:
                total_x = float(elem.attrib.get("x", "0") or "0")
                cur = parent_map.get(elem)
                while cur is not None:
                    tr = cur.attrib.get("transform", "")
                    m = re.search(r"translate\(\s*([-+]?\d*\.?\d+)", tr)
                    if m:
                        total_x += float(m.group(1))
                    cur = parent_map.get(cur)
                return total_x

            right_flank_texts = [
                elem
                for elem in root.iter()
                if _strip_ns(elem.tag) == "text"
                and any(tok in (elem.text or "") for tok in ("bhavya-portfolio", "smriti-sathi"))
                and _effective_x(elem) >= 880.0
            ]
            self.assertGreaterEqual(
                len(right_flank_texts),
                2,
                "Expected repos 4 & 5 to render in the right flank (x >= 880)",
            )

    def test_footer_aggregate_budget_with_extreme_counts_and_long_languages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cfg_path = tmp_dir / "cfg_extreme.json"
            fixture_path = tmp_dir / "fixture_extreme.json"
            out_path = tmp_dir / "out_extreme.svg"

            repos = ["MacGuard", "studysense", "keep-awake"]
            cfg_path.write_text(
                json.dumps({"owner": "yoursexybhavya", "repositories": repos}),
                encoding="utf-8",
            )
            fixture_path.write_text(
                json.dumps(
                    {
                        "MacGuard": _make_fixture_record(
                            "MacGuard",
                            language="Jupyter Notebook",
                            stars=999999,
                            forks=999999,
                        ),
                        "studysense": _make_fixture_record(
                            "studysense",
                            language="Objective-C++",
                            stars=999999,
                            forks=999999,
                        ),
                        "keep-awake": _make_fixture_record(
                            "keep-awake",
                            language="TypeScript",
                            stars=999999,
                            forks=999999,
                        ),
                    }
                ),
                encoding="utf-8",
            )

            res = _run_generator(
                [
                    "--config",
                    str(cfg_path),
                    "--fixture",
                    str(fixture_path),
                    "--output",
                    str(out_path),
                ]
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            root = ET.fromstring(out_path.read_text(encoding="utf-8"))

            agg_elems = [
                elem
                for elem in root.iter()
                if _strip_ns(elem.tag) == "text"
                and "".join(elem.itertext()).strip().startswith("AGGREGATE:")
            ]
            self.assertEqual(len(agg_elems), 1, "Expected single AGGREGATE footer <text>")
            agg_elem = agg_elems[0]
            agg_text = re.sub(r"\s+", " ", "".join(agg_elem.itertext()).strip())
            x_pos = float(agg_elem.attrib.get("x", "588"))
            char_width = 6.7  # Fira Code monospace advance at font-size=11
            self.assertLess(
                x_pos + len(agg_text) * char_width,
                1005.0,
                f"AGGREGATE footer too wide ({len(agg_text)} chars) and risks colliding with SYNCED: {agg_text!r}",
            )

    def test_null_fields_and_xml_special_chars_escaping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cfg_path = tmp_dir / "cfg_null.json"
            fixture_path = tmp_dir / "fixture_null.json"
            out_path = tmp_dir / "out_null.svg"

            cfg_path.write_text(
                json.dumps(
                    {
                        "owner": "yoursexybhavya",
                        "repositories": [
                            {"name": "MacGuard", "strand": 1},
                            {
                                "name": "studysense",
                                "strand": 2,
                                "tag": "A&B<C>",
                                "summary": "AI & ML <v2> \"core\" > all",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            fixture_path.write_text(
                json.dumps(
                    {
                        "MacGuard": _make_fixture_record(
                            "MacGuard",
                            description=None,
                            language=None,
                            stars=None,
                            forks=None,
                            pushed_at=None,
                            updated_at=None,
                        ),
                        "studysense": _make_fixture_record(
                            "studysense",
                            description="Fallback <ignored> & replaced",
                            language="Python",
                            stars=4,
                            forks=1,
                            pushed_at=None,
                            updated_at=None,
                        ),
                    }
                ),
                encoding="utf-8",
            )

            res = _run_generator(
                [
                    "--config",
                    str(cfg_path),
                    "--fixture",
                    str(fixture_path),
                    "--output",
                    str(out_path),
                ]
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            raw = out_path.read_text(encoding="utf-8")
            root = ET.fromstring(raw)
            svg_text = _collect_svg_text(root)
            self.assertIn("Active repository node", svg_text)
            self.assertIn("CODE", svg_text)
            self.assertIn("----", svg_text)
            self.assertIn("AI & ML <v2>", svg_text)

    def test_offline_with_cache_and_cache_miss_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cfg_path = tmp_dir / "cfg_offline.json"
            cache_path = tmp_dir / "cache.json"
            out_path = tmp_dir / "out_offline.svg"

            cfg_path.write_text(
                json.dumps(
                    {
                        "owner": "yoursexybhavya",
                        "repositories": [
                            {"name": "MacGuard", "strand": 1},
                            {"name": "studysense", "strand": 2, "summary": "Cached miss fallback"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            cache_path.write_text(
                json.dumps(
                    {
                        "yoursexybhavya/MacGuard": _make_fixture_record(
                            "MacGuard",
                            description="Cached MacGuard telemetry",
                            language="Swift",
                            stars=77,
                            forks=9,
                            pushed_at="2026-10-10T00:00:00Z",
                        )
                    }
                ),
                encoding="utf-8",
            )

            res = _run_generator(
                [
                    "--config",
                    str(cfg_path),
                    "--cache",
                    str(cache_path),
                    "--offline",
                    "--output",
                    str(out_path),
                ]
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            raw = out_path.read_text(encoding="utf-8")
            root = ET.fromstring(raw)
            svg_text = _collect_svg_text(root)
            _assert_repo_present(self, svg_text, raw, "MacGuard")
            _assert_repo_present(self, svg_text, raw, "studysense")
            self.assertIn("Cached MacGuard telemetry", svg_text)
            self.assertIn("77", svg_text)
            self.assertIn("Cached miss fallback", svg_text)

    def test_invalid_configs_fail_with_value_error(self) -> None:
        base_fixture = {
            f"repo-{i}": _make_fixture_record(f"repo-{i}") for i in range(1, 8)
        }
        cases = [
            ("empty_list", []),
            ("too_many_7", [f"repo-{i}" for i in range(1, 8)]),
            ("duplicate_case_insensitive", ["repo-1", "REPO-1"]),
            ("empty_name_str", [""]),
            ("empty_name_obj", [{"name": "   "}]),
            ("invalid_strand_4", [{"name": "repo-1", "strand": 4}]),
            ("missing_from_fixture", ["not-in-fixture"]),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            fixture_path = tmp_dir / "fixture.json"
            fixture_path.write_text(json.dumps(base_fixture), encoding="utf-8")

            for label, repos in cases:
                with self.subTest(case=label):
                    cfg_path = tmp_dir / f"{label}.json"
                    out_path = tmp_dir / f"{label}.svg"
                    cfg_path.write_text(
                        json.dumps({"owner": "yoursexybhavya", "repositories": repos}),
                        encoding="utf-8",
                    )
                    res = _run_generator(
                        [
                            "--config",
                            str(cfg_path),
                            "--fixture",
                            str(fixture_path),
                            "--output",
                            str(out_path),
                        ]
                    )
                    self.assertNotEqual(
                        res.returncode, 0, f"Expected non-zero exit for {label}"
                    )
                    combined = res.stderr + "\n" + res.stdout
                    self.assertIn(
                        "ValueError",
                        combined,
                        f"Expected ValueError in output for {label}, got:\n{combined}",
                    )

    def test_no_user_repo_enumeration_in_source_and_http_requests(self) -> None:
        source = SCRIPT_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source)
        docstring_nodes: set[int] = set()
        for parent in ast.walk(tree):
            if isinstance(
                parent,
                (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
            ) and parent.body:
                first_stmt = parent.body[0]
                if (
                    isinstance(first_stmt, ast.Expr)
                    and isinstance(first_stmt.value, ast.Constant)
                    and isinstance(first_stmt.value.value, str)
                ):
                    docstring_nodes.add(id(first_stmt.value))

        string_literals = [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstring_nodes
        ]
        for literal in string_literals:
            self.assertNotIn(
                "/users/",
                literal,
                f"Generator must not reference /users/ enumeration endpoint: {literal!r}",
            )

        # Black-box local HTTP mock server test verifying exact per-repo endpoints requested.
        requested_paths: list[str] = []

        class _MockGitHubHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                requested_paths.append(self.path)
                repo_name = self.path.rstrip("/").split("/")[-1]
                payload = _make_fixture_record(repo_name, stars=15, forks=2)
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MockGitHubHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_dir = Path(tmp)
                cfg_path = tmp_dir / "cfg_http.json"
                cache_path = tmp_dir / "cache_http.json"
                out_path = tmp_dir / "out_http.svg"
                cfg_path.write_text(
                    json.dumps(
                        {
                            "owner": "yoursexybhavya",
                            "repositories": ["MacGuard", "studysense"],
                        }
                    ),
                    encoding="utf-8",
                )

                bootstrap = (
                    "import runpy, sys, urllib.request\n"
                    f"orig_urlopen = urllib.request.urlopen\n"
                    f"def routed_urlopen(req, *a, **kw):\n"
                    f"    url = req.full_url if hasattr(req, 'full_url') else str(req)\n"
                    f"    if url.startswith('https://api.github.com'):\n"
                    f"        new_url = url.replace('https://api.github.com', 'http://127.0.0.1:{port}', 1)\n"
                    f"        if hasattr(req, 'full_url'):\n"
                    f"            req = urllib.request.Request(new_url, headers=dict(req.header_items()))\n"
                    f"        else:\n"
                    f"            req = new_url\n"
                    f"    return orig_urlopen(req, *a, **kw)\n"
                    "urllib.request.urlopen = routed_urlopen\n"
                    f"sys.argv = [{str(SCRIPT_PATH)!r}, '--config', {str(cfg_path)!r}, "
                    f"'--cache', {str(cache_path)!r}, '--output', {str(out_path)!r}]\n"
                    f"runpy.run_path({str(SCRIPT_PATH)!r}, run_name='__main__')\n"
                )
                res = subprocess.run(
                    [sys.executable, "-c", bootstrap],
                    cwd=str(REPO_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(res.returncode, 0, msg=res.stderr)
                self.assertEqual(
                    sorted(requested_paths),
                    ["/repos/yoursexybhavya/MacGuard", "/repos/yoursexybhavya/studysense"],
                )
                for path in requested_paths:
                    self.assertNotIn("/users/", path)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


class TestReadmePlacementAndIntegrity(unittest.TestCase):
    """Contract 3: README placement directly under social links and preservation of all assets."""

    def setUp(self) -> None:
        self.readme = README_PATH.read_text(encoding="utf-8")

    def test_multiverse_card_placed_between_social_links_and_protocol_badges(self) -> None:
        social_marker = "hits.sh/github.com/yoursexybhavya.svg"
        card_url = (
            "https://raw.githubusercontent.com/yoursexybhavya/yoursexybhavya/"
            "main/assets/multiverse-collector.svg"
        )
        protocol_marker = "PROTOCOL-DOOMSDAY"

        social_idx = self.readme.find(social_marker)
        card_idx = self.readme.find(card_url)
        protocol_idx = self.readme.find(protocol_marker)

        self.assertNotEqual(social_idx, -1, "Social links block missing from README.md")
        self.assertNotEqual(card_idx, -1, "Multiverse card reference missing from README.md")
        self.assertNotEqual(protocol_idx, -1, "PROTOCOL-DOOMSDAY badge missing from README.md")

        self.assertLess(social_idx, card_idx, "Card must appear after social links block")
        self.assertLess(card_idx, protocol_idx, "Card must appear before PROTOCOL-DOOMSDAY block")

        # Verify no extra sections were injected between social links and protocol badges.
        social_close = self.readme.find("</p>", social_idx)
        card_close = self.readme.find("</p>", card_idx)
        between_social_and_card = self.readme[social_close + len("</p>") : card_idx]
        self.assertIn('<p align="center">', between_social_and_card)
        between_card_and_protocol = self.readme[card_close + len("</p>") : protocol_idx]
        self.assertIn('<p align="center">', between_card_and_protocol)
        self.assertNotIn("<img", between_social_and_card.split('<p align="center">')[0])
        self.assertNotIn("<img", between_card_and_protocol.split('<p align="center">')[0])

    def test_preexisting_sections_preserved_in_order(self) -> None:
        ordered_markers = [
            "assets/yoursexybhavya-banner.svg",
            "readme-typing-svg.demolab.com",
            "hits.sh/github.com/yoursexybhavya.svg",
            "assets/multiverse-collector.svg",
            "PROTOCOL-DOOMSDAY",
            "dist/pet.svg",
            "assets/sec-terminal.svg",
            "assets/bhavya-terminal.svg",
            "assets/sec-projects.svg",
            "assets/card-smriti-sathi.svg",
            "assets/card-campus-finder.svg",
            "assets/sec-stack.svg",
            "skillicons.dev/icons",
            "assets/sec-telemetry.svg",
            "github-readme-stats.vercel.app",
            "streak-stats.demolab.com",
            "assets/sec-snake.svg",
            "output/github-contribution-grid-snake-dark.svg",
            "assets/sec-quote.svg",
            "assets/doomsday-quote.svg",
            "capsule-render.vercel.app",
        ]
        last_idx = -1
        for marker in ordered_markers:
            idx = self.readme.find(marker)
            self.assertNotEqual(idx, -1, f"Missing expected README marker: {marker!r}")
            self.assertGreater(
                idx, last_idx, f"README marker {marker!r} appeared out of order"
            )
            last_idx = idx

    def test_all_local_raw_assets_exist_and_tags_balanced(self) -> None:
        pattern = re.compile(
            r"https://raw\.githubusercontent\.com/yoursexybhavya/yoursexybhavya/main/((?:assets|dist)/[^\s\"'>]+)"
        )
        refs = pattern.findall(self.readme)
        self.assertGreater(len(refs), 0)
        for rel_path in refs:
            full_path = REPO_ROOT / rel_path
            self.assertTrue(
                full_path.is_file(),
                f"README.md references missing local file: {rel_path}",
            )

        for tag in ("p", "a", "picture"):
            opens = len(re.findall(rf"<{tag}(?:\s|>)", self.readme))
            closes = len(re.findall(rf"</{tag}>", self.readme))
            self.assertEqual(
                opens, closes, f"Unbalanced <{tag}> tags in README.md ({opens} != {closes})"
            )


class TestWorkflowValidity(unittest.TestCase):
    """Contract 4: GitHub Actions workflow validity & snake.yml preservation."""

    def test_multiverse_workflow_valid_and_staggered(self) -> None:
        self.assertTrue(
            MULTIVERSE_WORKFLOW_PATH.is_file(),
            f"Missing workflow: {MULTIVERSE_WORKFLOW_PATH}",
        )
        content = MULTIVERSE_WORKFLOW_PATH.read_text(encoding="utf-8")
        self.assertNotIn("\t", content, "YAML must not contain tab characters")

        for required_key in ("name:", "on:", "permissions:", "jobs:", "steps:"):
            self.assertIn(required_key, content)
        for trigger in ("push:", "schedule:", "workflow_dispatch:"):
            self.assertIn(trigger, content)

        self.assertIn("generate_multiverse_card.py", content)
        self.assertIn("git pull --rebase", content)

        cron_matches = re.findall(r"cron:\s*[\"']([^\"']+)[\"']", content)
        self.assertGreaterEqual(len(cron_matches), 1, "Expected cron schedule in multiverse.yml")
        for cron_expr in cron_matches:
            fields = cron_expr.split()
            self.assertEqual(len(fields), 5, f"Invalid 5-field cron expression: {cron_expr!r}")
            self.assertNotEqual(
                cron_expr,
                "0 */6 * * *",
                "multiverse.yml cron must be staggered away from snake.yml",
            )

    def test_snake_workflow_intact(self) -> None:
        self.assertTrue(SNAKE_WORKFLOW_PATH.is_file())
        snake = SNAKE_WORKFLOW_PATH.read_text(encoding="utf-8")
        for marker in (
            'cron: "0 */6 * * *"',
            "prsdx/github-pet",
            "Platane/snk",
            "upgrade_snake.py",
            "update_quote.py",
        ):
            self.assertIn(marker, snake, f"snake.yml appears modified (missing {marker!r})")


if __name__ == "__main__":
    unittest.main()
