#ufs.py
"""Nomes oficiais das Unidades da Federação disponíveis no dashboard."""

UFS = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas",
    "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal",
    "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão",
    "MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "MG": "Minas Gerais",
    "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco",
    "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima",
    "SC": "Santa Catarina", "SP": "São Paulo", "SE": "Sergipe",
    "TO": "Tocantins",
}

CAPITAIS_UFS = {
    "AC": ["Rio Branco", "RIO BRANCO"],
    "AL": ["Maceió", "MACEIO"],
    "AP": ["Macapá", "MACAPA"],
    "AM": ["Manaus", "MANAUS"],
    "BA": ["Salvador", "SALVADOR"],
    "CE": ["Fortaleza", "FORTALEZA"],
    "DF": ["Brasília", "BRASILIA"],
    "ES": ["Vitória", "VITORIA"],
    "GO": ["Goiânia", "GOIANIA"],
    "MA": ["São Luís", "SAO LUIS"],
    "MT": ["Cuiabá", "CUIABA"],
    "MS": ["Campo Grande", "CAMPO GRANDE"],
    "MG": ["Belo Horizonte", "BELO HORIZONTE"],
    "PA": ["Belém", "BELEM"],
    "PB": ["João Pessoa", "JOAO PESSOA"],
    "PR": ["Curitiba", "CURITIBA"],
    "PE": ["Recife", "RECIFE"],
    "PI": ["Teresina", "TERESINA"],
    "RJ": ["Rio de Janeiro", "RIO DE JANEIRO"],
    "RN": ["Natal", "NATAL"],
    "RS": ["Porto Alegre", "PORTO ALEGRE"],
    "RO": ["Porto Velho", "PORTO VELHO"],
    "RR": ["Boa Vista", "BOA VISTA"],
    "SC": ["Florianópolis", "FLORIANOPOLIS"],
    "SP": ["São Paulo", "SAO PAULO"],
    "SE": ["Aracaju", "ARACAJU"],
    "TO": ["Palmas", "PALMAS"]
}


def nome_uf(sigla: str) -> str:
    """Retorna o nome da UF a partir da sigla, validando a entrada."""
    codigo = str(sigla).strip().upper()
    if codigo not in UFS:
        raise ValueError(f"UF inválida: {sigla!r}")
    return UFS[codigo]

def obter_capital(uf: str) -> list | None:
    """
    Retorna os nomes da capital nos formatos original e normalizado.
    """
    return CAPITAIS_UFS.get(str(uf).strip().upper())