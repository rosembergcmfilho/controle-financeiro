"""
Faz o parsing de mensagens em texto livre tipo "50 mercado" ou
"gastei 80 reais de luz" e extrai (valor, categoria, descricao, tipo).
"""

import re
from db import listar_categorias

PALAVRAS_RECEITA = {"recebi", "ganhei", "salario", "salário", "entrada", "pix recebido"}

# aceita: "50", "50.90", "50,90", "R$ 50", "50 reais"
REGEX_VALOR = re.compile(r"(\d+[.,]?\d*)")


def _detectar_categoria(texto: str):
    texto_lower = texto.lower()
    for nome, palavras in listar_categorias():
        for palavra in palavras:
            if palavra and palavra in texto_lower:
                return nome
    return "Outros"


def _detectar_tipo(texto: str) -> str:
    texto_lower = texto.lower()
    for palavra in PALAVRAS_RECEITA:
        if palavra in texto_lower:
            return "receita"
    return "gasto"


def parse_mensagem(texto: str):
    """
    Retorna dict {valor, categoria, descricao, tipo} ou None se não
    conseguir identificar um valor na mensagem.
    """
    texto = texto.strip()
    match = REGEX_VALOR.search(texto)
    if not match:
        return None

    valor_str = match.group(1).replace(",", ".")
    try:
        valor = float(valor_str)
    except ValueError:
        return None

    if valor <= 0:
        return None

    descricao = (texto[: match.start()] + texto[match.end():]).strip()
    descricao = re.sub(r"\s+", " ", descricao)
    descricao = re.sub(r"\b(reais|real|rs|r\$)\b", "", descricao, flags=re.IGNORECASE).strip()

    categoria = _detectar_categoria(texto)
    tipo = _detectar_tipo(texto)

    return {
        "valor": valor,
        "categoria": categoria,
        "descricao": descricao or "(sem descrição)",
        "tipo": tipo,
    }
