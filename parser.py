"""
Faz o parsing de mensagens em texto livre tipo "50 mercado" ou
"gastei 80 reais de luz" e extrai (valor, categoria, descricao, tipo).
"""

import re
from db import listar_categorias

PALAVRAS_RECEITA = {"recebi", "ganhei", "salario", "salário", "entrada", "pix recebido"}

# aceita: "50", "50.90", "50,90", "R$ 50", "50 reais"
REGEX_VALOR = re.compile(r"(\d+[.,]?\d*)")

# captura "cartao nubank", "cartão Inter", etc. — o nome vai até o fim da
# frase ou até a próxima palavra reservada (reais, real, rs)
REGEX_CARTAO = re.compile(r"cart[aã]o\s+([a-zA-ZÀ-ÿ0-9]+)", re.IGNORECASE)

# captura "parcela 1/2", "parcela 01/02", "1/2 parcelas" etc.
REGEX_PARCELA = re.compile(r"parcela\s+(\d+)\s*/\s*(\d+)", re.IGNORECASE)


def extrair_cartao(texto: str):
    """Retorna o nome do cartão citado na mensagem (ex: 'cartao nubank' -> 'nubank'), ou None."""
    match = REGEX_CARTAO.search(texto)
    if match:
        return match.group(1)
    return None


def extrair_parcela(texto: str):
    """Retorna (parcela_atual, parcela_total) se a mensagem citar 'parcela N/M', senão None."""
    match = REGEX_PARCELA.search(texto)
    if match:
        atual, total = int(match.group(1)), int(match.group(2))
        if 1 <= atual <= total and total > 1:
            return atual, total
    return None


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
    Retorna dict {valor, categoria, descricao, tipo, cartao, parcela_atual,
    parcela_total} ou None se não conseguir identificar um valor na
    mensagem. 'cartao' vem None quando a mensagem não menciona nenhum
    cartão. 'parcela_atual'/'parcela_total' vêm None quando a mensagem não
    menciona parcelamento.
    """
    texto = texto.strip()

    parcela = extrair_parcela(texto)
    # remove a menção à parcela ANTES de procurar o valor, para que os
    # números "1" e "2" de "parcela 1/2" não sejam confundidos com o valor
    texto_sem_parcela = REGEX_PARCELA.sub("", texto)

    match = REGEX_VALOR.search(texto_sem_parcela)
    if not match:
        return None

    valor_str = match.group(1).replace(",", ".")
    try:
        valor = float(valor_str)
    except ValueError:
        return None

    if valor <= 0:
        return None

    cartao = extrair_cartao(texto)

    # remove o valor, a menção ao cartão e à parcela (se houver) para montar a descrição
    texto_sem_valor = texto_sem_parcela[: match.start()] + texto_sem_parcela[match.end():]
    descricao = REGEX_CARTAO.sub("", texto_sem_valor).strip()
    descricao = re.sub(r"\s+", " ", descricao)
    descricao = re.sub(r"\b(reais|real|rs|r\$)\b", "", descricao, flags=re.IGNORECASE).strip()

    categoria = _detectar_categoria(texto)
    tipo = _detectar_tipo(texto)

    parcela_atual, parcela_total = parcela if parcela else (None, None)

    return {
        "valor": valor,
        "categoria": categoria,
        "descricao": descricao or "(sem descrição)",
        "tipo": tipo,
        "cartao": cartao,
        "parcela_atual": parcela_atual,
        "parcela_total": parcela_total,
    }
