"""What customers ask and no source of listings answers.

Naming the gap ("the listing does not say whether there is an elevator") helps more than a summary
of the listing, and invents nothing. The advertiser sometimes mentions the subject in the
description, so a topic may also say which words are worth quoting.
"""

from typing import NamedTuple


class Topic(NamedTuple):
    """Words of a question, written without accents, and the name of what is missing."""

    words: str
    en: str
    pt: str
    es: str
    quote: str = ""  # words of the description, in English, that are worth quoting
    money: bool = False  # "how much is it?" asks about this, not about the rent


TOPICS = [
    Topic(
        r"(?:(?:precis|exig|necesit|requier|pag|inclu)\w+ (?:de |un |um |o |el )*)?seguro "
        r"(?:fianca|residencial|incendio|aluguel|de (?:alquiler|hogar|impago|vida))|"
        r"(?:precis|exig|necesit|requier|pag|inclu)\w+ (?:de |un |um |o |el )*seguro|"
        r"(?:renters? |home )?insurance",
        "whether insurance is required",
        "se algum seguro é exigido",
        "si se exige algún seguro",
        money=True,
    ),
    Topic(
        r"caucao|fianca|fianza|deposit|(?<!tem )(?<!com )(?<!um )deposito",
        "the deposit",
        "o valor da caução",
        "el valor del depósito",
        money=True,
    ),
    Topic(
        r"(?:custam?|e|valor|preco|price|cost|much|cuesta|precio)(?: \w+){0,3} "
        r"(?:vagas?|garagem|parking|garage|estacionamiento|garaje)",
        "the price of parking",
        "o preço da vaga",
        "el precio del estacionamiento",
        money=True,
    ),
    Topic(
        r"taxas?|fees?|hoa|tasas?|expensas|gastos comunes|(?:com|mais|valor do|preco do|taxa de|"
        r"paga|pagar|inclui|quanto e o|quanto custa o|cuanto es el) (?:o )?condominio",
        "the fees",
        "o valor do condomínio e de outras taxas",
        "los gastos comunes y otras tasas",
        money=True,
    ),
    Topic(
        r"negoci\w+|descontos?|discounts?|descuentos?|rebaja|"
        r"(?:baixar|reduzir|diminuir|lower|reduce|bajar) (?:o|the|el) (?:preco|valor|aluguel|price|rent|precio|alquiler)",
        "whether the rent is negotiable",
        "se o aluguel é negociável",
        "si el alquiler es negociable",
        money=True,
    ),
    Topic(
        r"renda|comprov\w+|fiador\w*|avalista|aval|income|credit(?: score| check)?|cosigner|"
        r"guarantor|ingresos|documentos?|documents?|documentacion|requisitos?|requirements?",
        "what is required to rent it",
        "o que é exigido para alugar",
        "qué se exige para alquilar",
        money=True,
    ),
    Topic(
        r"mobilia\w*|mobiliad[oa]s?|moveis|furnish\w*|furniture|amueblad[oa]s?|muebles",
        "whether it is furnished",
        "se é mobiliado",
        "si está amueblado",
        quote=r"furnished",
    ),
    Topic(
        r"andar(?:es)?|(?:what|which|first|second|third|top|ground|last|high) floor|"
        r"(?:que|primer|segundo|tercer|ultimo) (?:piso|planta)|(?:que|primera) planta",
        "which floor it is on",
        "o andar",
        "en qué piso está",
    ),
    Topic(
        r"elevador(?:es)?|ascensor(?:es)?|elevators?",
        "whether there is an elevator",
        "se há elevador",
        "si hay ascensor",
    ),
    Topic(
        r"varandas?|sacadas?|balcon(?:y|ies|es)?|terraco|terraza|terrace|patio|quintal|jardim|"
        r"jardin|garden|(?:back)?yard",
        "whether there is a balcony or a garden",
        "se há varanda ou área externa",
        "si hay balcón o zona exterior",
        quote=r"balcon\w+|terrace|patio|backyard|outdoor",
    ),
    Topic(
        r"lava-? ?loucas|dishwasher|lavavajillas|geladeira|fridge|refrigerator|nevera|refrigerador|"
        r"fogao|forno|stove|oven|horno|cozinha|kitchen|cocina|eletrodomesticos|appliances|"
        r"electrodomesticos|microondas|microwave",
        "what the kitchen has",
        "o que há na cozinha",
        "qué tiene la cocina",
        quote=r"kitchen|appliances",
    ),
    Topic(  # "vagas" stays in the text, so that the question about parking is answered too
        r"quantas(?= vagas)|how many(?= parking| cars)|cuantos(?= estacionamientos| coches| carros)",
        "how many parking spaces there are",
        "quantas vagas há",
        "cuántas plazas de estacionamiento hay",
    ),
    Topic(
        r"fum(?:ar|a|ante|antes|ador\w*)|smok\w+",
        "the smoking rules",
        "as regras sobre fumar",
        "las reglas sobre fumar",
    ),
    Topic(
        r"subloc\w+|sublet\w*|sublease|airbnb|subarrend\w+|subalquil\w+",
        "the rules about subletting",
        "as regras sobre sublocação",
        "las reglas sobre subarriendo",
    ),
    Topic(
        r"pintar|paint\w*|reform\w+|mudar a cor|furar|renovat\w+|decorar|decorate",
        "whether changes to the home are allowed",
        "se é permitido fazer mudanças no imóvel",
        "si se permiten cambios en el inmueble",
    ),
    Topic(
        r"barulh\w+|silencio\w*|tranquil\w+|nois\w+|quiet|loud|ruid\w+",
        "how quiet it is",
        "se é silencioso",
        "si es silencioso",
        quote=r"quiet",
    ),
    Topic(
        r"luz (?:natural|do sol|del sol)|ensolarad\w+|iluminad\w+|natural light|sunlight|sunny|"
        r"bright|soleado|luminos\w+",
        "how much natural light it gets",
        "se tem boa luz natural",
        "si tiene buena luz natural",
        quote=r"natural light|bright|windows",
    ),
    Topic(
        r"(?<!ocean )(?<!sea )views?|vistas?(?! (?:para|pro|do|al|a|mar)\b)",
        "what the view is like",
        "como é a vista",
        "cómo es la vista",
        quote=r"views?|waterfront",
    ),
    Topic(
        r"cadeira de rodas|wheelchair|silla de ruedas|acessi\w+|accessib\w+|accesib\w+",
        "whether it is wheelchair accessible",
        "se é acessível para cadeira de rodas",
        "si es accesible en silla de ruedas",
    ),
]
