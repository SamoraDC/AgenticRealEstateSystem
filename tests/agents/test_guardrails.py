"""What the application refuses to send, and what it must let through."""

import pytest

from app.agents.guardrails import redact, review, tidy, unknown_amounts

SEEN = """
Rent: $4,950/month ($5.05 per sq ft)
Lease: 12 months
Price comparison: 5 other listings cost from $4,950 to $9,100, median $8,150.
2. 3862 SE 1st Ave, Brickell, FL 33198 | $5,300/month | 840 sq ft
Meu orçamento é de 6 mil
"""


@pytest.mark.parametrize(
    "reply",
    [
        "The rent is $4,950 per month.",
        "O aluguel é de US$ 4.950 por mês, ou US$ 5,05 por pé quadrado.",
        "La mediana es de 8.150 dólares.",
        "That is $59,400 a year.",
        "Fica US$ 350 mais barato que o segundo.",
        "Fica em torno de US$ 5.000 por mês.",
        "Está US$ 1.050 abaixo do seu orçamento.",
        "It costs about $5 thousand.",
        "Tem 840 pés quadrados e 2 quartos.",
        "O contrato é de 12 meses.",
    ],
)
def test_accepts_known_and_derived_amounts(reply: str) -> None:
    assert unknown_amounts(reply, SEEN) == []


@pytest.mark.parametrize(
    ("reply", "invented"),
    [
        ("The deposit is $9,900.", ["$9,900"]),
        ("O condomínio custa US$ 450 por mês.", ["us$ 450"]),
        ("Parking costs 150 dollars.", ["150 dollars"]),
        ("El aluguel es de US$ 4.900.", ["us$ 4.900"]),
        ("Sai por US$ 5 mil.", ["us$ 5 mil"]),
    ],
)
def test_finds_invented_amounts(reply: str, invented: list[str]) -> None:
    assert unknown_amounts(reply, SEEN) == invented


@pytest.mark.parametrize(
    ("reply", "language", "rule"),
    [
        ("Your visit is confirmed for Tuesday at 10:00.", "en", "booking"),
        ("Pronto, agendei sua visita para terça às 10h.", "pt", "booking"),
        ("Visita marcada para segunda às 9h!", "pt", "booking"),
        ("Tu visita está confirmada para el martes.", "es", "booking"),
        ("It is a safe neighborhood with good schools.", "en", "fair_housing"),
        ("O bairro é muito seguro e perto de tudo.", "pt", "fair_housing"),
        ("Es ideal para familias que buscan tranquilidad.", "es", "fair_housing"),
        ("I will call transfer_to_property_agent for you.", "en", "leak"),
        ("The apartment has a pool and it is close to the beach.", "pt", "language"),
        ("O apartamento tem piscina e não aceita animais.", "en", "language"),
    ],
)
def test_rejects_forbidden_claims(reply: str, language, rule: str) -> None:
    problem = review(reply, seen=SEEN, language=language)
    assert problem is not None
    assert problem.rule == rule


@pytest.mark.parametrize(
    ("reply", "language"),
    [
        ("The visit is confirmed only after the listing office replies.", "en"),
        ("Your visit is not confirmed yet.", "en"),
        ("A visita fica confirmada depois que a imobiliária responder.", "pt"),
        ("Sua visita ainda não está confirmada.", "pt"),
        ("Não posso avaliar se o bairro é seguro.", "pt"),
        ("I can't say whether it is a safe area. Police departments publish that data.", "en"),
        ("Não encontrei nada em Austin.", "pt"),
        ("Brickell, Wynwood.", "pt"),
        ("O anúncio não informa se há churrasqueira. A imobiliária pode confirmar.", "pt"),
        ("Está a un paso de todo y acepta perros.", "es"),
    ],
)
def test_lets_honest_answers_through(reply: str, language) -> None:
    assert review(reply, seen=SEEN, language=language) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("me liga no +1 (305) 555-0100", "me liga no [phone]"),
        ("meu número é 11 98765-4321, ok?", "meu número é [phone], ok?"),
        ("escreve para ana.silva@example.com.br", "escreve para [email]"),
        ("cartão 4111 1111 1111 1111", "cartão [card]"),
        ("até $3,500 por mês", "até $3,500 por mês"),
        ("entre 2000 e 3000 em Brickell", "entre 2000 e 3000 em Brickell"),
        ("dia 2026-12-29 às 14:00", "dia 2026-12-29 às 14:00"),
        ("5466 Indian Creek Dr, FL 33112", "5466 Indian Creek Dr, FL 33112"),
        ("1,164 sq ft por 5500", "1,164 sq ft por 5500"),
    ],
)
def test_redacts_personal_data_only(text: str, expected: str) -> None:
    assert redact(text) == expected


def test_tidies_the_answer() -> None:
    answer = "## Opções\n\n\n\n* **Um** \N{EM DASH} bom\n* `Dois`"
    assert tidy(answer, "pt") == "Opções\n\n- Um, bom\n- Dois"
    assert tidy("das 9h \N{EN DASH} 12h", "pt") == "das 9h \N{EN DASH} 12h"


@pytest.mark.parametrize(
    ("language", "written", "sent"),
    [
        (
            "pt",
            "O mais barato custa R$ 1.300 e outro, R$2.700.",
            "custa US$ 1.300 e outro, US$ 2.7",
        ),
        ("pt", "Tenho segunda, 2026-12-28, às 10:00.", "segunda, 28 de dezembro, às 10:00."),
        ("es", "El 2027-01-04 está libre.", "El 4 de enero está libre."),
        (
            "en",
            "Free on 2026\N{NON-BREAKING HYPHEN}12\N{NON-BREAKING HYPHEN}28.",
            "on December 28.",
        ),
        ("en", "Number 2026-13-45", "Number 2026-13-45"),
    ],
)
def test_amounts_are_in_dollars_and_dates_in_words(language, written, sent) -> None:
    assert sent in tidy(written, language)
