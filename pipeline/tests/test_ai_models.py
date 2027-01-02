"""Finding and grouping declared AI models and tools (spec.md §7.1)."""

from pathlib import Path

import pytest

from pipeline import ai_models
from pipeline.ai_models import NOT_NAMED, Catalogue

LIST = """
not_stated: [unknown, none, '.*\\bnot (named|stated)\\b.*']
not_ai: ['lean( ?4)?', 'mathlib', 'python']
models:
  Anthropic:
    Claude Opus 5.5: {match: 'claude[- ]?opus[- ]?5[.-]5'}
    Claude: {match: 'claude', generic: family}
    Anthropic: {match: 'anthropic', generic: company}
  OpenAI:
    GPT-6.2 Sol: {match: 'gpt-?6\\.2[- ]?sol'}
    GPT-6: {match: 'gpt-?6'}
    OpenAI: {match: 'openai', generic: company}
  Google:
    Gemini: {match: 'gemini', generic: family}
tools:
  Anthropic:
    Claude Code: {match: 'claude[- ]code'}
  OpenAI:
    Codex: {match: 'codex'}
"""


@pytest.fixture
def catalogue(tmp_path: Path) -> Catalogue:
    path = tmp_path / "ai_models.yaml"
    path.write_text(LIST)
    return ai_models.load(path)


def names(found: ai_models.Found) -> list[str]:
    return [n.name for n in found.names]


def test_a_model_and_its_tool(catalogue: Catalogue) -> None:
    found = ai_models.classify(catalogue, ["claude-opus-5-5", "claude-code"])
    assert names(found) == ["Claude Opus 5.5", "Claude Code"]
    assert [n.kind for n in found.names] == ["model", "tool"]
    assert not found.unknown


def test_the_longest_name_wins(catalogue: Catalogue) -> None:
    assert names(ai_models.classify(catalogue, ["gpt-6.2-sol"])) == ["GPT-6.2 Sol"]
    # "Claude Code" is a tool, not also the model Claude.
    assert names(ai_models.classify(catalogue, ["Claude Code"])) == ["Claude Code"]


def test_one_text_can_name_a_model_and_a_tool(catalogue: Catalogue) -> None:
    assert names(ai_models.classify(catalogue, ["OpenAI GPT-6 (Codex)"])) == ["GPT-6", "Codex"]


def test_a_company_gives_way_to_a_precise_name(catalogue: Catalogue) -> None:
    assert names(ai_models.classify(catalogue, ["OpenAI Codex"])) == ["Codex"]
    assert names(ai_models.classify(catalogue, ["Anthropic Claude"])) == ["Claude"]
    assert names(ai_models.classify(catalogue, ["OpenAI"])) == ["OpenAI"]


def test_not_stated_and_unknown(catalogue: Catalogue) -> None:
    assert ai_models.classify(catalogue, ["unknown", " ", "None"]) == ai_models.Found([], False)
    found = ai_models.classify(catalogue, ["GRACE", "GPT-6"])
    assert names(found) == ["GPT-6"]
    assert found.unknown


def test_declared_text_is_kept_trimmed_once() -> None:
    assert ai_models.declared([" gpt-6 ", None, "gpt-6", "", "x" * 3000]) == ["gpt-6", "x" * 2000]


def test_free_text_keeps_only_known_names(catalogue: Catalogue) -> None:
    text = "Alice Smith (@alice), with AI agents (Antigravity / Gemini, Claude, Codex)"
    assert ai_models.find_in_text(catalogue, text) == ["Gemini", "Claude", "Codex"]
    text = "Bob Jones with Claude (Anthropic)"
    assert ai_models.find_in_text(catalogue, text) == ["Claude", "Anthropic"]


@pytest.mark.parametrize(
    "text",
    [
        "Claude Dupont (@claude)",  # a person
        "Ann Lee, with Claude Dupont",  # a person, after a cue
        "measured with Gemini/GMOS spectra",  # a telescope
        "Ann Lee, using Gemini North",  # a telescope
    ],
)
def test_family_names_in_free_text_need_an_ai_context(catalogue: Catalogue, text: str) -> None:
    assert ai_models.find_in_text(catalogue, text) == []


def test_free_text_that_names_no_known_ai(catalogue: Catalogue) -> None:
    assert ai_models.find_in_text(catalogue, "@x, with Muse Ember 1.1 (AI agent)") == [NOT_NAMED]
    assert ai_models.find_in_text(catalogue, "Ann Lee (@ann)") == []
    # A precise name counts anywhere.
    assert ai_models.find_in_text(catalogue, "Claude Opus 5.5 did the search") == [
        "Claude Opus 5.5"
    ]


def test_not_named_is_neither_known_nor_unknown(catalogue: Catalogue) -> None:
    assert ai_models.classify(catalogue, [NOT_NAMED]) == ai_models.Found([], False)


def test_software_that_is_not_ai_is_left_out(catalogue: Catalogue) -> None:
    reader = ai_models.Reader(catalogue)
    assert reader.fields(["Lean 4 (v4.36.0)", "Lean FRO Lean 4", "Mathlib community Mathlib"]) == []
    assert reader.fields(["Lean 4, GPT-6"]) == ["GPT-6"]
    assert reader.unknown == {}


def test_phrases_that_name_nothing_are_not_stated(catalogue: Catalogue) -> None:
    reader = ai_models.Reader(catalogue)
    assert reader.fields(["Unreleased internal OpenAI model, not named in the release"]) == [
        "OpenAI"
    ]
    assert reader.unknown == {}


def test_phrases_saying_an_ai_was_used_give_ai_not_named() -> None:
    reader = ai_models.Reader(ai_models.load())
    assert reader.fields(["not named in the release"]) == ["AI, not named"]
    assert reader.fields(["version not stated"]) == ["AI, not named"]
    # Saying nothing is not saying that an AI was used.
    assert reader.fields(["not stated"]) == []
    assert reader.fields(["unknown"]) == []
    assert reader.unknown == {}


@pytest.mark.parametrize(
    ("declared", "names"),
    [
        ("GPT-6 (snapshot not recorded)", ["GPT-6"]),
        ("Claude Opus 5.5, exact revision not recorded", ["Claude Opus 5.5"]),
        ("exact per-session model versions not fully recorded", [NOT_NAMED]),
        ("leanstral-1-5", ["leanstral-1-5"]),
        ("qwen4-max", ["qwen4-max"]),
        ("MAI Code 2 Flash", ["MAI Code 2 Flash"]),
        ("Doubao (豆包)", ["Doubao"]),
        ("Claude Opus 4.8", ["Claude Opus 4.8"]),
        ("claude-fable-5-1", ["claude-fable-5-1"]),
        ("Claude Fable 5 (Anthropic)", ["Claude Fable 5", "Anthropic"]),
        ("claude-fable-5-2", ["claude-fable-5-2"]),
        ("Claude Fable 5.3", ["Claude Fable"]),
        ("Step 5", ["Step 5"]),
        ("Grok Bot", ["Grok Bot"]),
        ("ChatGPT5.6", ["ChatGPT5.6"]),
        ("Luna 6", ["Luna 6"]),
        ("Sol", ["Sol"]),
        ("GPT-6.2 Sol", ["GPT-6.2 Sol"]),
        ("ChatGPT5.6 Sol", ["ChatGPT5.6 Sol"]),
        ("qwen3.8-27b", ["qwen3.8-27b"]),
        ("Muse (Meta AI)", ["Muse"]),
        ("leanstral, Mistral", ["leanstral", "Mistral"]),
        ("Kimi models (Moonshot AI), including K3.1 Pro", ["Kimi", "K3.1 Pro"]),
        ("GPT-6.1 Sol, High reasoning", ["GPT-6.1 Sol"]),
        ("grange-1", [NOT_NAMED]),
        ("large language models via a proving harness", [NOT_NAMED]),
        ("Certo", []),
    ],
)
def test_names_and_phrases_from_palomar(declared: str, names: list[str]) -> None:
    assert ai_models.Reader().fields([declared]) == names


def test_a_long_description_is_read_whole() -> None:
    reader = ai_models.Reader()
    work = "statements, the lemma and reduction proofs, the certificate generator, a critic"
    assert reader.fields([f"Claude Opus 5.5 ({work}, and more), then Opus 4.6"]) == [
        "Claude Opus 5.5",
        "Opus 4.6",
    ]
    assert reader.unknown == {}


def test_a_description_beside_a_known_name_is_not_an_unknown_ai() -> None:
    reader = ai_models.Reader()
    assert reader.fields(["GPT-6 Astra (OpenAI): prover, adversary, for the port to 4.35"]) == [
        "GPT-6 Astra",
        "OpenAI",
    ]
    assert reader.unknown == {}
    # What looks like a name, stands alone or is joined by a plus sign is still one.
    assert reader.fields(["GPT-6, Newmodel"]) == ["GPT-6", ai_models.OTHER]
    assert reader.fields(["GPT-6, newmodel-2"]) == ["GPT-6", ai_models.OTHER]
    assert reader.fields(["newmodel"]) == [ai_models.OTHER]
    assert reader.fields(["claude-code + newtool"]) == ["claude-code", ai_models.OTHER]


@pytest.mark.parametrize(
    ("declared", "model"),
    [
        ("Claude Opus 5.6", "Claude Opus 5.6"),
        ("claude-opus-5-6", "Claude Opus 5.6"),
        ("Opus 5.6 (1M context)", "Claude Opus 5.6"),
        ("claude-sonnet-5-6", "Claude Sonnet 5.6"),
        ("Sonnet 5.6", "Claude Sonnet 5.6"),
        ("GPT-5.6", "GPT-5.6"),
    ],
)
def test_models_of_21_december_2026_keep_their_version(declared: str, model: str) -> None:
    stored = ai_models.Reader().fields([declared])
    assert [n.name for n in ai_models.classify(ai_models.default(), stored).names] == [model]
